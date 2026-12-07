using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace AgentOrange;

/// <summary>One thing an asset check looked at: pass, warn, fail or skipped, with a line on what it found.</summary>
public sealed record AssetCheckItem(string Id, string Name, string Result, string Detail);

/// <summary>
/// The last check of an asset's file, which Agent Orange ran itself, so an agent can't call an asset
/// ready by eye. It's kept with the file's SHA-256, so a file changed since reads as not checked.
/// </summary>
public sealed record AssetCheck(string Path, long Size, string Sha256, DateTimeOffset At, string Tool, int Objects, int Triangles, double[]? Dimensions, List<AssetCheckItem> Checks, string? About = null)
{
    [JsonIgnore]
    public int Fails => Checks.Count(each => each.Result == "fail");
    [JsonIgnore]
    public int Warnings => Checks.Count(each => each.Result == "warn");
    [JsonIgnore]
    public bool Passed => Fails == 0;

    /// <summary>A few words for a card: "Checks passed", "2 problems", "Checks passed, 3 warnings".</summary>
    [JsonIgnore]
    public string Summary => Fails > 0
        ? $"{Fails} {(Fails == 1 ? "problem" : "problems")}{(Warnings > 0 ? $", {Warnings} {(Warnings == 1 ? "warning" : "warnings")}" : "")}"
        : Warnings > 0 ? $"Checks passed, {Warnings} {(Warnings == 1 ? "warning" : "warnings")}" : "Checks passed";
}

/// <summary>
/// Agent Orange's own checks of an asset's file. For now, 3D files, opened in Blender with no window
/// (Checks/asset_check.py): loose geometry, faces with no area, edges with three or more faces,
/// faces pointing inwards, holes, pinched vertices, faces and parts through each other, floating
/// parts, unapplied scale, UVs, materials and size.
/// </summary>
internal static class AssetChecks
{
    public static readonly string[] BlenderEndings = [".blend", ".glb", ".gltf", ".fbx", ".obj", ".stl", ".ply", ".usd", ".usda", ".usdc", ".usdz", ".abc"];
    private static readonly TimeSpan Longest = TimeSpan.FromMinutes(3);

    private static string Script => Path.Combine(AppContext.BaseDirectory, "Checks", "asset_check.py");

    public static bool CanCheck(string file) => BlenderEndings.Contains(Path.GetExtension(file).ToLowerInvariant());

    public static string Sha256Of(string file)
    {
        using var stream = File.OpenRead(file);
        return Convert.ToHexString(SHA256.HashData(stream));
    }

    /// <summary>Checks the file in Blender. The path kept is the one given, such as its place in the project's folder.</summary>
    public static async Task<AssetCheck> RunAsync(string blenderProgram, string file, string keptPath)
    {
        var result = Path.Combine(Path.GetTempPath(), $"agent-orange-check-{Guid.NewGuid():N}.json");
        try
        {
            var start = new ProcessStartInfo(blenderProgram) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
            start.ArgumentList.Add("--background");
            start.ArgumentList.Add("--factory-startup");
            // A .blend can carry scripts that run as it opens.
            start.ArgumentList.Add("--disable-autoexec");
            if (Path.GetExtension(file).Equals(".blend", StringComparison.OrdinalIgnoreCase)) start.ArgumentList.Add(file);
            start.ArgumentList.Add("--python");
            start.ArgumentList.Add(Script);
            start.ArgumentList.Add("--");
            start.ArgumentList.Add(file);
            start.ArgumentList.Add(result);

            var sha256 = Sha256Of(file);
            var size = new FileInfo(file).Length;
            using var process = Process.Start(start) ?? throw new InvalidOperationException("Blender didn't start.");
            var output = process.StandardOutput.ReadToEndAsync();
            var errors = process.StandardError.ReadToEndAsync();
            using var limit = new CancellationTokenSource(Longest);
            try
            {
                await process.WaitForExitAsync(limit.Token);
            }
            catch (OperationCanceledException)
            {
                process.Kill(entireProcessTree: true);
                throw new InvalidOperationException($"Blender took longer than {Longest.TotalMinutes:0} minutes to check it, so it was stopped.");
            }

            if (!File.Exists(result))
            {
                var said = (await errors + "\n" + await output).Trim();
                throw new InvalidOperationException($"Blender ended without a result{(said.Length > 0 ? ": " + said[Math.Max(0, said.Length - 600)..] : ".")}");
            }
            using var read = JsonDocument.Parse(await File.ReadAllTextAsync(result));
            var root = read.RootElement;
            if (!root.GetProperty("ok").GetBoolean()) throw new InvalidOperationException(root.TryGetProperty("error", out var error) ? error.GetString() : "Blender couldn't check it.");
            var checks = root.GetProperty("checks").EnumerateArray()
                .Select(each => new AssetCheckItem(each.GetProperty("id").GetString() ?? "", each.GetProperty("name").GetString() ?? "", each.GetProperty("result").GetString() ?? "", each.GetProperty("detail").GetString() ?? ""))
                .ToList();
            double[]? dimensions = root.TryGetProperty("size", out var measured) && measured.ValueKind == JsonValueKind.Array ? [.. measured.EnumerateArray().Select(each => each.GetDouble())] : null;
            return new AssetCheck(keptPath, size, sha256, DateTimeOffset.UtcNow, $"Blender {root.GetProperty("blender").GetString()}",
                root.GetProperty("objects").GetInt32(), root.GetProperty("triangles").GetInt32(), dimensions, checks);
        }
        finally
        {
            try { File.Delete(result); } catch (IOException) { }
        }
    }

    /// <summary>
    /// The check for an agent: one line when it's clean, and otherwise a line for each thing that
    /// didn't pass, with the passes counted, so a clean check costs almost nothing to read. Everything
    /// gives every line, passes too, as the card's tooltip shows.
    /// </summary>
    public static string Describe(AssetCheck check, bool everything = false)
    {
        var what = check.About ?? $"{check.Objects} {(check.Objects == 1 ? "object" : "objects")}, {check.Triangles:N0} triangles"
            + (check.Dimensions is [var x, var y, var z] ? $", {x:0.###} × {y:0.###} × {z:0.###} m" : "");
        var lines = new List<string> { $"{check.Path}: {check.Summary}. {what}. Checked {(check.Tool == "Agent Orange" ? "by Agent Orange" : $"in {check.Tool}")}." };
        var shown = everything ? check.Checks : [.. check.Checks.Where(each => each.Result != "pass")];
        foreach (var item in shown.OrderBy(each => each.Result switch { "fail" => 0, "warn" => 1, "skipped" => 2, _ => 3 }))
        {
            var mark = item.Result switch { "fail" => "FAIL", "warn" => "warn", "skipped" => "skipped", _ => "pass" };
            lines.Add($"- {mark}: {item.Name}. {item.Detail}");
        }
        var passed = check.Checks.Count(each => each.Result == "pass");
        if (!everything && passed > 0 && shown.Count > 0)
            lines.Add($"- {passed} other {(passed == 1 ? "check" : "checks")} passed: {string.Join(", ", check.Checks.Where(each => each.Result == "pass").Select(each => each.Name.ToLowerInvariant()))}.");
        return string.Join("\n", lines);
    }
}
