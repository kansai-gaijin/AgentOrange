using System.IO;
using System.Net.Http;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Windows.Threading;

namespace AgentOrange;

/// <summary>
/// The Claude models the model picker offers, copied from T3 Code's ModelManifest: a manifest that
/// comes with the app (client/model-manifest.json), and the same file read again from this repo's
/// main branch on GitHub every hour, so a new model can be picked without an update. Whichever says
/// it was updated last wins, and the one fetched is kept in the agent folder for the next start.
/// Models marked legacy sit behind Show more, and a current one released in the last week is New.
/// </summary>
internal static class ModelManifest
{
    private const string Url = "https://raw.githubusercontent.com/kansai-gaijin/AgentOrange/main/client/model-manifest.json";
    private static readonly TimeSpan Fresh = TimeSpan.FromHours(1);
    // GitHub's raw files are cached about this long, so asking sooner buys nothing.
    private static readonly TimeSpan FreshOnDemand = TimeSpan.FromMinutes(5);
    // A failed fetch isn't tried again for this long, so being offline costs nothing.
    private static readonly TimeSpan RetryAfter = TimeSpan.FromMinutes(5);
    private static readonly TimeSpan NewFor = TimeSpan.FromDays(7);
    private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(10) };

    // As T3 Code lists Claude's efforts, for a model the manifest has no profile for.
    private static readonly List<ClaudeEffort> FallbackEfforts =
        [new("low", "Low", false), new("medium", "Medium", true), new("high", "High", false), new("xhigh", "Extra High", false), new("max", "Max", false)];

    public sealed record ClaudeEffort(string Id, string Name, bool IsDefault);
    public sealed record ClaudeModel(string Id, string Name, bool IsLegacy, bool IsNew, List<ClaudeEffort> Efforts);

    private static JsonObject? _manifest;
    private static DateTimeOffset? _fetchedAt;
    private static DateTimeOffset? _lastAttempt;
    private static string? _cacheFile;
    private static bool _refreshing;

    /// <summary>Raised on the window's thread when a newer manifest arrives.</summary>
    public static event Action? Changed;

    /// <summary>Every Claude model it lists, current ones first, as the manifest orders them.</summary>
    public static List<ClaudeModel> Claude { get; private set; } = [];

    /// <summary>The model Claude Code uses unless told, by the manifest.</summary>
    public static string? DefaultClaude { get; private set; }

    /// <summary>Reads the bundled manifest and the one kept from last time, then asks GitHub every hour.</summary>
    public static void Start(string agentFolder, bool fetch = true)
    {
        _cacheFile = fetch ? Path.Combine(agentFolder, "model-manifest.json") : null;
        var bundled = Read(Path.Combine(AppContext.BaseDirectory, "model-manifest.json"));
        _manifest = bundled;
        try
        {
            if (_cacheFile is not null && File.Exists(_cacheFile) && JsonNode.Parse(File.ReadAllText(_cacheFile)) is JsonObject kept
                && kept["manifest"] is JsonObject cached && IsValid(cached) && UpdatedAt(cached) >= UpdatedAt(bundled))
            {
                _manifest = cached;
                _fetchedAt = kept["fetchedAt"]?.GetValue<string>() is { } at && DateTimeOffset.TryParse(at, out var when) ? when : null;
            }
        }
        catch (Exception error) when (error is IOException or JsonException or InvalidOperationException or FormatException)
        {
            AppLog.Write($"Skipped the kept model manifest: {error.Message}");
        }
        Resolve();
        if (_cacheFile is null) return;
        _ = RefreshAsync();
        var timer = new DispatcherTimer { Interval = Fresh };
        timer.Tick += (_, _) => _ = RefreshAsync();
        timer.Start();
    }

    /// <summary>When the model picker opens: asks again if the last answer is over five minutes old.</summary>
    public static void RefreshOnDemand() => _ = RefreshAsync(FreshOnDemand);

    private static async Task RefreshAsync(TimeSpan? fresh = null)
    {
        var now = DateTimeOffset.UtcNow;
        if (_refreshing || _cacheFile is null) return;
        if (_fetchedAt is { } fetched && now - fetched < (fresh ?? Fresh)) return;
        if (_lastAttempt is { } tried && now - tried < RetryAfter) return;
        _refreshing = true;
        _lastAttempt = now;
        try
        {
            if (JsonNode.Parse(await Http.GetStringAsync(Url)) is not JsonObject got || !IsValid(got) || UpdatedAt(got) < UpdatedAt(_manifest)) return;
            var changed = got.ToJsonString() != _manifest?.ToJsonString();
            _manifest = got;
            _fetchedAt = now;
            try
            {
                var temporary = _cacheFile + ".tmp";
                await File.WriteAllTextAsync(temporary, new JsonObject { ["fetchedAt"] = now, ["manifest"] = got.DeepClone() }.ToJsonString());
                File.Move(temporary, _cacheFile, overwrite: true);
            }
            catch (IOException error)
            {
                AppLog.Write($"Couldn't keep the model manifest: {error.Message}");
            }
            if (changed)
            {
                Resolve();
                Changed?.Invoke();
            }
        }
        catch (Exception error) when (error is HttpRequestException or TaskCanceledException or JsonException or InvalidOperationException)
        {
            // Offline, or GitHub didn't answer: the one in hand stands.
        }
        finally
        {
            _refreshing = false;
        }
    }

    private static JsonObject? Read(string file)
    {
        try
        {
            return JsonNode.Parse(File.ReadAllText(file)) is JsonObject read && IsValid(read) ? read : null;
        }
        catch (Exception error) when (error is IOException or JsonException)
        {
            AppLog.Write($"The bundled model manifest couldn't be read: {error.Message}");
            return null;
        }
    }

    // As T3 Code checks it: version 1, each model once, and every profile and the default it names there.
    private static bool IsValid(JsonObject manifest)
    {
        try
        {
            if (manifest["version"]?.GetValue<int>() != 1) return false;
            if (manifest["providers"]?["claudeAgent"] is not JsonObject catalog || catalog["models"] is not JsonArray models) return false;
            var profiles = catalog["profiles"] as JsonObject ?? [];
            var slugs = new HashSet<string>();
            foreach (var model in models)
            {
                if (model?["slug"]?.GetValue<string>() is not { Length: > 0 } slug || model["name"]?.GetValue<string>() is not { Length: > 0 } || !slugs.Add(slug)) return false;
                if (model["status"]?.GetValue<string>() is not ("current" or "legacy")) return false;
                if (model["profile"]?.GetValue<string>() is { } profile && !profiles.ContainsKey(profile)) return false;
            }
            return catalog["defaults"]?["chat"]?.GetValue<string>() is not { } chat || slugs.Contains(chat);
        }
        catch (Exception error) when (error is InvalidOperationException or FormatException)
        {
            return false;
        }
    }

    private static DateTimeOffset UpdatedAt(JsonObject? manifest) =>
        manifest?["updatedAt"]?.GetValue<string>() is { } at && DateTimeOffset.TryParse(at, out var parsed) ? parsed : DateTimeOffset.MinValue;

    private static void Resolve()
    {
        if (_manifest?["providers"]?["claudeAgent"] is not JsonObject catalog)
        {
            Claude = [];
            DefaultClaude = null;
            return;
        }
        var profiles = catalog["profiles"] as JsonObject ?? [];
        var now = DateTimeOffset.UtcNow;
        var models = new List<ClaudeModel>();
        foreach (var model in (catalog["models"] as JsonArray ?? []).OfType<JsonObject>())
        {
            var legacy = model["status"]?.GetValue<string>() == "legacy";
            var released = model["releasedAt"]?.GetValue<string>() is { } at && DateTimeOffset.TryParse(at, out var day) ? day : (DateTimeOffset?)null;
            var isNew = !legacy && released is { } since && now >= since && now - since < NewFor;
            var profile = model["profile"]?.GetValue<string>() is { } name ? profiles[name] as JsonObject : null;
            models.Add(new ClaudeModel(model["slug"]!.GetValue<string>(), model["name"]!.GetValue<string>(), legacy, isNew, EffortsOf(profile)));
        }
        Claude = [.. models.Where(each => !each.IsLegacy), .. models.Where(each => each.IsLegacy)];
        DefaultClaude = catalog["defaults"]?["chat"]?.GetValue<string>();
    }

    // The profile's reasoning levels that Claude Code takes as they are: T3's own extras (Ultracode,
    // Ultrathink), which it maps to another effort or puts in the prompt, are left out.
    private static List<ClaudeEffort> EffortsOf(JsonObject? profile)
    {
        var descriptor = (profile?["capabilities"]?["optionDescriptors"] as JsonArray ?? []).OfType<JsonObject>().FirstOrDefault(each => each["id"]?.GetValue<string>() == "effort");
        if (descriptor?["options"] is not JsonArray options) return FallbackEfforts;
        var mapped = (profile?["adapter"]?["claudeCode"]?["effortMap"] as JsonObject)?.Select(each => each.Key).ToHashSet() ?? [];
        var inPrompt = (descriptor["promptInjectedValues"] as JsonArray ?? []).Select(each => each?.GetValue<string>()).ToHashSet();
        var efforts = options.OfType<JsonObject>()
            .Select(each => (Id: each["id"]?.GetValue<string>() ?? "", Name: each["label"]?.GetValue<string>() ?? "", IsDefault: each["isDefault"]?.GetValue<bool>() == true))
            .Where(each => each.Id.Length > 0 && !mapped.Contains(each.Id) && !inPrompt.Contains(each.Id))
            .Select(each => new ClaudeEffort(each.Id, each.Name, each.IsDefault))
            .ToList();
        return efforts.Count > 0 ? efforts : FallbackEfforts;
    }

    /// <summary>A Claude model's name, or null when the manifest doesn't list it.</summary>
    public static string? NameOf(string? id) => Claude.FirstOrDefault(each => each.Id == id)?.Name;

    /// <summary>How hard a Claude model can think; the manifest's default model's when none is picked.</summary>
    public static List<ClaudeEffort> EffortsFor(string? id) =>
        Claude.FirstOrDefault(each => each.Id == (id ?? DefaultClaude))?.Efforts ?? FallbackEfforts;
}
