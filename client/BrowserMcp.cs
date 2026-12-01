using System.Diagnostics;
using System.IO;

namespace AgentOrange;

/// <summary>
/// A web game's engine is the browser. Its agents get Microsoft's Playwright MCP
/// (github.com/microsoft/playwright-mcp, Apache-2.0) as their MCP server "browser": a browser of
/// their own that they open the game in, play with keys and clicks, and look at through screenshots,
/// the page's console and its own JavaScript. Agent Orange installs it with npm into the agent files
/// folder, pinned to one version, the first time a web project needs it.
///
/// It runs Microsoft Edge, which every Windows PC has, so no browser is downloaded; headless, so
/// nothing opens on the person's screen; and isolated, with a fresh profile kept in memory, so no
/// cookies or logins of anyone's are in it. Each session starts its own.
/// </summary>
internal static class BrowserMcp
{
    public const string Version = "0.0.85";
    public const string ServerName = "browser";

    private static Task<string?>? _settingUp;

    private static string Folder(string agentFolder) => Path.Combine(agentFolder, "browser-mcp", Version);

    private static string Cli(string agentFolder) => Path.Combine(Folder(agentFolder), "node_modules", "@playwright", "mcp", "cli.js");

    public static bool IsSetUp(string agentFolder) => File.Exists(Cli(agentFolder)) && NodeProgram() is not null;

    /// <summary>Node, as found on PATH, which the server runs in.</summary>
    public static string? NodeProgram() =>
        (Environment.GetEnvironmentVariable("PATH") ?? "").Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries)
            .Select(folder => Path.Combine(folder.Trim('"'), "node.exe"))
            .FirstOrDefault(File.Exists);

    /// <summary>What the session runs it with, after node.</summary>
    public static string[] Arguments(string agentFolder) =>
        [Cli(agentFolder), "--browser", "msedge", "--headless", "--isolated", "--output-dir", Path.Combine(agentFolder, "browser-output")];

    /// <summary>Installs it, once at a time, if it isn't. Says what went wrong, or null when it's ready.</summary>
    public static Task<string?> SetUpAsync(string agentFolder)
    {
        if (IsSetUp(agentFolder)) return Task.FromResult<string?>(null);
        if (_settingUp is { IsCompleted: false } running) return running;
        return _settingUp = InstallAsync(agentFolder);
    }

    private static async Task<string?> InstallAsync(string agentFolder)
    {
        if (NodeProgram() is null) return "The browser for web games needs Node.js on this PC, and it isn't on PATH.";
        var folder = Folder(agentFolder);
        Directory.CreateDirectory(folder);
        AppLog.Write($"Setting up Playwright MCP {Version} for web games…");
        // npm is a .cmd, which only cmd runs.
        var start = new ProcessStartInfo("cmd.exe") { WorkingDirectory = folder, UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
        foreach (var argument in new[] { "/d", "/c", "npm", "install", "--prefix", folder, "--no-audit", "--no-fund", "--loglevel", "error", $"@playwright/mcp@{Version}" }) start.ArgumentList.Add(argument);
        try
        {
            using var run = Process.Start(start)!;
            var output = run.StandardOutput.ReadToEndAsync();
            var errors = run.StandardError.ReadToEndAsync();
            await run.WaitForExitAsync();
            var said = (await errors + "\n" + await output).Trim();
            AppLog.Write($"Playwright MCP {Version}: npm install → {run.ExitCode}{(said.Length > 0 ? $": {(said.Length > 600 ? said[^600..] : said)}" : "")}");
            return run.ExitCode == 0 && File.Exists(Cli(agentFolder)) ? null : $"npm couldn't install Playwright MCP: {(said.Length > 300 ? said[^300..] : said)}";
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            return error.Message;
        }
    }

    /// <summary>What a web game's agents are told about their browser.</summary>
    public static string Briefing(bool ready) => ready
        ? """
          ## The game's engine is the browser

          This is a web game, made without an engine. Your MCP server "browser" is a browser of your own (Microsoft Edge, headless, with a fresh profile), to play and check the game in. Each conversation has its own, and nothing shows on the person's screen.
          - Start the game's dev server in the background, as the project says (such as npm run dev), then browser_navigate to its address.
          - Look with browser_take_screenshot; a canvas game shows nothing in browser_snapshot, which reads the page's elements.
          - Play with browser_press_key, browser_click and browser_type, and wait with browser_wait_for, not sleep.
          - Read browser_console_messages after it loads and after you play: an error there is a bug, even when the picture looks right.
          - Read and set the game's state with browser_evaluate. Give the game a small debug object on window, such as window.__game, with ways to load a level, jump to a state and read what's happening, so checks don't rest on clicking through menus; add one when it has none, kept out of release builds.
          """
        : """
          ## The game's engine is the browser

          This is a web game, made without an engine. Agent Orange gives its agents a browser to play it in (Playwright MCP), but it isn't set up on this PC yet: it needs Node.js, and Agent Orange installs the rest the first time. If it isn't there in your next conversation, tell the person, as it may be missing Node.js.
          """;
}
