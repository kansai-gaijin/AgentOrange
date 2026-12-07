using System.Diagnostics;
using System.IO;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace AgentOrange;

/// <summary>
/// Agent Orange's checks of a picture (a texture, sprite, icon, concept or render), answered with
/// numbers rather than a look, as an agent can miss what's plain to a person: nothing in it, one flat
/// colour, far too dark or blown out, and a sprite cut off at its edge. The ideas follow the render
/// oracle in Jolteon (github.com/wrong-nebula/jolteon, MIT), written again here for any picture.
/// PNG, JPEG, BMP, GIF, TIFF and WebP are read by Windows; TGA, DDS, EXR and PSD with ffmpeg when
/// it's on PATH.
/// </summary>
internal static class ImageChecks
{
    private static readonly string[] Windows = [".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp"];
    private static readonly string[] ByFfmpeg = [".tga", ".dds", ".exr", ".psd"];
    public static readonly string[] Endings = [.. Windows, .. ByFfmpeg];

    // Name parts that mark a map holding data rather than a picture, whose brightness means nothing.
    private static readonly HashSet<string> DataMaps = new(StringComparer.OrdinalIgnoreCase)
    {
        "n", "nrm", "nor", "normal", "normals", "normalmap", "r", "rough", "roughness", "m", "metal", "metallic", "metalness",
        "orm", "arm", "rma", "mra", "mask", "masks", "ao", "occlusion", "ambientocclusion", "h", "height", "heightmap",
        "disp", "displacement", "bump", "spec", "specular", "gloss", "opacity", "alpha", "id", "curvature", "cavity",
        "e", "emissive", "emission", "thickness", "sss", "flow", "depth",
    };

    public static bool CanCheck(string file) => Endings.Contains(Path.GetExtension(file).ToLowerInvariant());

    public static async Task<AssetCheck> RunAsync(string file, string keptPath)
    {
        var sha256 = AssetChecks.Sha256Of(file);
        var size = new FileInfo(file).Length;
        var ending = Path.GetExtension(file).ToLowerInvariant();
        byte[] bytes = ByFfmpeg.Contains(ending)
            ? await ToPngAsync(AudioChecks.FfmpegProgram() ?? throw new InvalidOperationException($"Agent Orange reads {ending} pictures with ffmpeg, which isn't on PATH on this PC. Check a PNG export, or ask the person to install ffmpeg."), file)
            : await File.ReadAllBytesAsync(file);
        return await Task.Run(() => Measure(bytes, Path.GetFileNameWithoutExtension(file), ending, keptPath, size, sha256));
    }

    // The first frame or layer, as a PNG on ffmpeg's output.
    private static async Task<byte[]> ToPngAsync(string ffmpeg, string file)
    {
        var start = new ProcessStartInfo(ffmpeg) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
        foreach (var argument in new[] { "-v", "error", "-nostdin", "-i", file, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-pix_fmt", "rgba", "-" }) start.ArgumentList.Add(argument);
        using var process = Process.Start(start) ?? throw new InvalidOperationException("ffmpeg didn't start.");
        using var output = new MemoryStream();
        var copying = process.StandardOutput.BaseStream.CopyToAsync(output);
        var errors = process.StandardError.ReadToEndAsync();
        using var limit = new CancellationTokenSource(TimeSpan.FromMinutes(2));
        try
        {
            await process.WaitForExitAsync(limit.Token);
        }
        catch (OperationCanceledException)
        {
            process.Kill(entireProcessTree: true);
            throw new InvalidOperationException("ffmpeg took longer than 2 minutes to read it, so it was stopped.");
        }
        await copying;
        if (process.ExitCode != 0 || output.Length == 0) throw new InvalidOperationException($"ffmpeg couldn't read it: {(await errors).Trim()}");
        return output.ToArray();
    }

    private static AssetCheck Measure(byte[] bytes, string name, string ending, string keptPath, long fileSize, string sha256)
    {
        BitmapSource frame;
        try
        {
            using var stream = new MemoryStream(bytes);
            var decoder = BitmapDecoder.Create(stream, BitmapCreateOptions.PreservePixelFormat, BitmapCacheOption.OnLoad);
            frame = decoder.Frames[0];
        }
        catch (Exception error) when (error is NotSupportedException or FileFormatException or ArgumentException or IOException)
        {
            throw new InvalidOperationException($"Windows can't read this picture: {error.Message}");
        }
        // A picture with no alpha converts to fully opaque, so transparency shows in the pixels alone.
        var bgra = new FormatConvertedBitmap(frame, PixelFormats.Bgra32, null, 0);
        int width = bgra.PixelWidth, height = bgra.PixelHeight;
        var pixels = new byte[width * height * 4];
        bgra.CopyPixels(pixels, width * 4, 0);

        // Brightness (Rec. 709 of the stored values) and colour spread of what can be seen, and where
        // what's solid meets the picture's edge.
        var histogram = new long[1024];
        var low = new int[] { 255, 255, 255 };
        var high = new int[] { 0, 0, 0 };
        long seen = 0, clear = 0, dark = 0, blown = 0, alphaLow = 255, alphaHigh = 0;
        double sum = 0, sumSquares = 0, sumR = 0, sumG = 0, sumB = 0;
        long edgeSolid = 0, edgeAll = 0;
        bool left = false, right = false, top = false, bottom = false;
        for (var y = 0; y < height; y++)
        {
            for (var x = 0; x < width; x++)
            {
                var at = (y * width + x) * 4;
                int b = pixels[at], g = pixels[at + 1], r = pixels[at + 2], a = pixels[at + 3];
                alphaLow = Math.Min(alphaLow, a);
                alphaHigh = Math.Max(alphaHigh, a);
                var onEdge = x == 0 || y == 0 || x == width - 1 || y == height - 1;
                if (onEdge)
                {
                    edgeAll++;
                    if (a >= 128)
                    {
                        edgeSolid++;
                        if (x == 0) left = true;
                        if (x == width - 1) right = true;
                        if (y == 0) top = true;
                        if (y == height - 1) bottom = true;
                    }
                }
                if (a == 0) { clear++; continue; }
                if (a < 128) continue;
                seen++;
                var lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0;
                histogram[Math.Min(1023, (int)(lum * 1024))]++;
                sum += lum;
                sumSquares += lum * lum;
                sumR += r; sumG += g; sumB += b;
                if (lum < 0.02) dark++;
                if (r >= 254 && g >= 254 && b >= 254) blown++;
                if (r < low[0]) low[0] = r; if (r > high[0]) high[0] = r;
                if (g < low[1]) low[1] = g; if (g > high[1]) high[1] = g;
                if (b < low[2]) low[2] = b; if (b > high[2]) high[2] = b;
            }
        }

        var total = (long)width * height;
        var checks = new List<AssetCheckItem>();
        void Add(string id, string what, string result, string detail) => checks.Add(new AssetCheckItem(id, what, result, detail));
        var transparent = alphaLow < 255;
        var about = $"{width} × {height} px, {ending.TrimStart('.').ToUpperInvariant()}" + (transparent ? ", with transparency" : "");

        if (seen == 0)
        {
            Add("empty", "Something to see", "fail", clear == total ? "Every pixel is fully transparent." : "No pixel is more than half opaque.");
            return new AssetCheck(keptPath, fileSize, sha256, DateTimeOffset.UtcNow, "Agent Orange", 0, 0, null, checks, about);
        }
        Add("empty", "Something to see", "pass", transparent ? $"{100.0 * seen / total:0.#}% of it is solid." : "It's all solid.");

        double Percentile(double p)
        {
            var wanted = (long)Math.Ceiling(p * seen);
            long running = 0;
            for (var i = 0; i < histogram.Length; i++)
            {
                running += histogram[i];
                if (running >= wanted) return (i + 0.5) / 1024.0;
            }
            return 1;
        }
        var mean = sum / seen;
        var spread = Math.Sqrt(Math.Max(0, sumSquares / seen - mean * mean));
        var range = Percentile(0.99) - Percentile(0.01);
        var colourRange = Enumerable.Range(0, 3).Max(i => high[i] - low[i]) / 255.0;
        var shapedByAlpha = transparent && alphaHigh - alphaLow > 64;
        var flat = spread <= 0.01 && range <= 0.05 && colourRange <= 0.05;
        Add("flat", "More than one flat colour",
            flat && !shapedByAlpha ? "fail" : "pass",
            flat && !shapedByAlpha
                ? $"It's one flat colour, RGB {(int)(sumR / seen)}, {(int)(sumG / seen)}, {(int)(sumB / seen)}, which is usually a render, export or bake that came out blank."
                : flat ? "One colour, shaped by its transparency." : $"Brightness varies (spread {spread:0.###}, 1st to 99th percentile {range:0.##}).");

        // How bright it is means nothing for a map holding data, such as a normal or roughness map.
        var words = name.Split(['_', '-', '.', ' '], StringSplitOptions.RemoveEmptyEntries);
        var normalColoured = sumB / seen > 0.7 * 255 && Math.Abs(sumR / seen - 128) < 0.1 * 255 && Math.Abs(sumG / seen - 128) < 0.1 * 255;
        var dataMap = words.Length > 1 && words.Skip(1).Any(DataMaps.Contains) || normalColoured;
        var median = Percentile(0.5);
        var darkShare = 100.0 * dark / seen;
        var blownShare = 100.0 * blown / seen;
        if (dataMap)
            Add("exposure", "Not too dark or blown out", "skipped", normalColoured ? "It looks like a normal map, so its brightness isn't a picture's." : "Its name marks a data map (such as a normal, roughness or mask map), so its brightness isn't a picture's.");
        else if (median < 0.04 || darkShare > 55)
            Add("exposure", "Not too dark or blown out", "warn", $"Very dark: half of it is under {median * 100:0.#}% brightness and {darkShare:0.#}% is near black. Fine for a night scene or a dark texture; otherwise the light or exposure is off.");
        else if (median > 0.85 || blownShare > 25)
            Add("exposure", "Not too dark or blown out", "warn", $"Very bright: half of it is over {median * 100:0.#}% brightness and {blownShare:0.#}% is pure white. Fine for a picture on white or a snow texture; otherwise it's blown out.");
        else
            Add("exposure", "Not too dark or blown out", "pass", $"Middle brightness {median * 100:0.#}%, {darkShare:0.#}% near black, {blownShare:0.#}% pure white.");

        // A sprite or cut-out should sit inside its picture with a clear border.
        if (transparent && clear > total / 20)
        {
            var sides = new[] { (left, "left"), (right, "right"), (top, "top"), (bottom, "bottom") }.Where(each => each.Item1).Select(each => each.Item2).ToList();
            Add("cut_off", "Nothing cut off at the edge", sides.Count > 0 ? "warn" : "pass",
                sides.Count > 0
                    ? $"Solid pixels touch the {string.Join(" and ", sides)} edge ({edgeSolid} of {edgeAll} edge pixels), so the subject may be cut off. Fine for a tiling texture or a frame meant to reach the edge."
                    : "The solid part sits inside a clear border.");
        }
        else
            Add("cut_off", "Nothing cut off at the edge", "skipped", "No transparent surround to measure against.");

        var largest = Math.Max(width, height);
        Add("size", "A sensible size", largest > 8192 ? "warn" : "pass",
            largest > 8192 ? $"{width} × {height} px is past 8192 on a side, which most engines and GPUs won't load whole." : $"{width} × {height} px.");

        return new AssetCheck(keptPath, fileSize, sha256, DateTimeOffset.UtcNow, "Agent Orange", 0, 0, null, checks, about);
    }
}
