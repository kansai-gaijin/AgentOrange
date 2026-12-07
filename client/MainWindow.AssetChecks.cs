using System.IO;
using System.Text.Json.Nodes;

namespace AgentOrange;

/// <summary>
/// check_asset: Agent Orange checks an asset's file itself, in Blender with no window, and keeps the
/// result with the asset, so whether it's sound doesn't rest on an agent's word. A 3D model can only
/// go to Needs review once its file's last check has no problems, and the file hasn't changed since.
/// </summary>
public partial class MainWindow
{
    private McpTool CheckAssetTool() => new("check_asset",
        "Checks an asset's file and keeps the result with the asset, where the person sees it: Agent Orange runs the checks itself (3D files in Blender with no window). "
        + "For 3D files (" + string.Join(", ", AssetChecks.BlenderEndings) + "): loose vertices and edges, faces with no area, edges with three or more faces, faces pointing inwards (problems), "
        + "and holes, pinched vertices, faces or parts through each other, floating parts, unapplied scale, missing UVs or materials and an odd size (warnings, which can be fine, such as holes in a leaf card). "
        + "For sound files (" + string.Join(", ", AudioChecks.Endings) + "; WAV always, others when ffmpeg is installed), measured as you can't listen: clipping and silence (problems), "
        + "and headroom (true peak), DC offset, clicks, silence or a cut at either end, stereo balance and mono, and loudness in LUFS (warnings), with a spectrogram to look at. "
        + "For 3D files with animation, each clip is played through: rotations keyed the long way round, planted feet that slide, bones that jump in one frame, and skin squashed flat when posed (warnings). "
        + "For pictures (" + string.Join(", ", ImageChecks.Endings) + "; the last four when ffmpeg is installed), measured so you don't have to judge by eye: fully transparent or one flat colour (problems), "
        + "and very dark or blown out (not for data maps such as normal or roughness maps), a sprite cut off at its edge, and over 8192 px on a side (warnings). "
        + "A 3D model can only be set to Needs review once its file's last check has no problems and the file hasn't changed since. Run it on the file you'd have the person deliver, after every change.",
        new JsonObject
        {
            ["card"] = Text("The asset, by name or id."),
            ["file"] = Text("Its file, by its path in the project's folder, such as Art/Props/Barrel.glb or Audio/Jump.wav."),
        },
        ["card", "file"], (_, _) => "", CheckAssetAsync);

    private async Task<object> CheckAssetAsync(Project project, JsonObject given)
    {
        var card = FindCard(project, AssetsPage, Required(given, "card"));
        var asked = Required(given, "file");
        var full = ReviewFile(project, asked, "file");
        var folder = ProjectFolder(project.Id);
        var inFolder = folder is null ? null : Path.GetRelativePath(folder, full);
        if (inFolder is null || inFolder.StartsWith("..", StringComparison.Ordinal) || Path.IsPathRooted(inFolder))
            throw new McpException(-32602, $"file: {asked} isn't in the project's folder{(folder is null ? "" : $", {folder}")}. Save it there, where the person can deliver it from, then check it.");
        if (AudioChecks.CanCheck(full)) return await CheckSoundAsync(project, card, full, inFolder.Replace('\\', '/'));
        if (ImageChecks.CanCheck(full)) return await CheckPictureAsync(project, card, full, inFolder.Replace('\\', '/'));
        if (!AssetChecks.CanCheck(full))
            throw new McpException(-32602, $"file: Agent Orange checks 3D files ({string.Join(", ", AssetChecks.BlenderEndings)}), sound files ({string.Join(", ", AudioChecks.Endings)}) and pictures ({string.Join(", ", ImageChecks.Endings)}) so far.");
        if (EditorMonitor.Named("blender") is not { } blender || Settings.Editors.SettingsOf(blender).ProgramPath is not { Length: > 0 } program || !File.Exists(program))
            return "Agent Orange checks 3D files in Blender, which isn't set up on this PC. Ask the person to set it up in Settings › Tools.";

        AssetCheck check;
        try
        {
            check = await Task.Run(() => AssetChecks.RunAsync(program, full, inFolder.Replace('\\', '/')));
        }
        catch (Exception error) when (error is InvalidOperationException or IOException or System.Text.Json.JsonException or System.ComponentModel.Win32Exception or KeyNotFoundException)
        {
            return $"Agent Orange couldn't check {inFolder}: {error.Message}";
        }
        _database.SetAssetCheck(card.Id, check);
        McpChanged(project);
        var next = check.Passed
            ? "No problems, so it can go to Needs review once the warnings are seen to or are fine for this asset."
            : "Fix the problems, then check it again.";
        return $"Checked {CardName(card, AssetsPage)}. {AssetChecks.Describe(check)}\n\n{next}";
    }

    // A sound file, measured by Agent Orange itself, with its spectrogram for the agent to look at.
    private async Task<object> CheckSoundAsync(Project project, BoardCard card, string full, string inFolder)
    {
        AssetCheck check;
        byte[] spectrogram;
        try
        {
            (check, spectrogram) = await AudioChecks.RunAsync(full, inFolder);
        }
        catch (Exception error) when (error is InvalidOperationException or IOException or OperationCanceledException or System.ComponentModel.Win32Exception)
        {
            return $"Agent Orange couldn't check {inFolder}: {error.Message}";
        }
        _database.SetAssetCheck(card.Id, check);
        McpChanged(project);
        var next = check.Passed ? "No problems. Look at the warnings and the spectrogram (time across, 40 Hz to 16 kHz up, brighter is louder) before calling it ready." : "Fix the problems, then check it again.";
        return new JsonObject
        {
            ["content"] = new JsonArray(
                new JsonObject { ["type"] = "text", ["text"] = $"Checked {CardName(card, AssetsPage)}. {AssetChecks.Describe(check)}\n\n{next}" },
                new JsonObject { ["type"] = "image", ["data"] = Convert.ToBase64String(spectrogram), ["mimeType"] = "image/png" }),
        };
    }

    // A picture, measured by Agent Orange itself.
    private async Task<object> CheckPictureAsync(Project project, BoardCard card, string full, string inFolder)
    {
        AssetCheck check;
        try
        {
            check = await ImageChecks.RunAsync(full, inFolder);
        }
        catch (Exception error) when (error is InvalidOperationException or IOException or OperationCanceledException or System.ComponentModel.Win32Exception)
        {
            return $"Agent Orange couldn't check {inFolder}: {error.Message}";
        }
        _database.SetAssetCheck(card.Id, check);
        McpChanged(project);
        var next = check.Passed ? "No problems. The numbers can't say whether it looks right, so still look at it before calling it ready." : "Fix the problems, then check it again.";
        return $"Checked {CardName(card, AssetsPage)}. {AssetChecks.Describe(check)}\n\n{next}";
    }

    /// <summary>
    /// Why a 3D model can't go to Needs review yet, or null when it can: its file's last check had
    /// problems, or the file has changed since, or it was never checked.
    /// </summary>
    private string? NotReadyForReview(Project project, BoardCard card, AssetDetails details)
    {
        if (details.Type != "model") return null;
        var name = CardName(card, AssetsPage);
        if (_database.GetAssetCheck(card.Id) is not { } check)
            return $"status: {name} is a 3D model, so Agent Orange checks its file before the person sees it. Run check_asset on the file first.";
        if (!check.Passed)
            return $"status: {name}'s file, {check.Path}, had {check.Fails} {(check.Fails == 1 ? "problem" : "problems")} when it was last checked: "
                + string.Join("; ", check.Checks.Where(each => each.Result == "fail").Select(each => each.Detail)) + " Fix them and run check_asset again.";
        var folder = ProjectFolder(project.Id);
        var full = folder is null ? check.Path : Path.Combine(folder, check.Path);
        if (!File.Exists(full))
            return $"status: {name}'s checked file, {check.Path}, isn't there any more. Run check_asset on its file.";
        if (!AssetChecks.Sha256Of(full).Equals(check.Sha256, StringComparison.OrdinalIgnoreCase))
            return $"status: {name}'s file, {check.Path}, has changed since it was checked. Run check_asset again.";
        return null;
    }
}
