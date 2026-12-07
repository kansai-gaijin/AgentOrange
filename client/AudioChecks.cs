using System.Diagnostics;
using System.IO;
using System.Numerics;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace AgentOrange;

/// <summary>
/// Agent Orange's checks of a sound file, measured rather than listened to, as agents can't hear:
/// clipping, headroom (true peak, read between the samples), DC offset, clicks, silence at either end,
/// an abrupt start or end, stereo balance and what's lost in mono, and loudness (LUFS, as
/// ITU-R BS.1770 has it), with a spectrogram to look at. WAV is read here; other formats are
/// decoded with ffmpeg when it's on PATH. The idea follows the sound check in Keep Warm
/// (github.com/awesomeguy2323/keep-warm), written again here.
/// </summary>
internal static class AudioChecks
{
    public static readonly string[] Endings = [".wav", ".ogg", ".mp3", ".flac", ".m4a", ".aac", ".opus", ".aif", ".aiff", ".wma"];

    public static bool CanCheck(string file) => Endings.Contains(Path.GetExtension(file).ToLowerInvariant());

    public static string? FfmpegProgram() =>
        (Environment.GetEnvironmentVariable("PATH") ?? "").Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries)
            .Select(folder => Path.Combine(folder.Trim('"'), "ffmpeg.exe"))
            .FirstOrDefault(File.Exists);

    private sealed record Sound(int Rate, int Bits, bool Float, float[][] Channels)
    {
        public int Frames => Channels.Length == 0 ? 0 : Channels[0].Length;
    }

    /// <summary>Checks the file, and gives the check with a spectrogram of it as a PNG.</summary>
    public static async Task<(AssetCheck Check, byte[] Spectrogram)> RunAsync(string file, string keptPath)
    {
        var sha256 = AssetChecks.Sha256Of(file);
        var size = new FileInfo(file).Length;
        byte[] wav;
        if (Path.GetExtension(file).Equals(".wav", StringComparison.OrdinalIgnoreCase)) wav = await File.ReadAllBytesAsync(file);
        else wav = await DecodeAsync(FfmpegProgram() ?? throw new InvalidOperationException($"Agent Orange reads WAV itself, and other sound files with ffmpeg, which isn't on PATH on this PC. Check a WAV export, or ask the person to install ffmpeg."), file);
        var sound = ReadWav(wav);
        if (sound.Frames == 0) throw new InvalidOperationException("The file has no sound in it.");
        return await Task.Run(() => (Measure(sound, keptPath, size, sha256), Spectrogram(sound)));
    }

    // Decoded to 32-bit float WAV on its output, channels and rate as they are.
    private static async Task<byte[]> DecodeAsync(string ffmpeg, string file)
    {
        var start = new ProcessStartInfo(ffmpeg) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
        foreach (var argument in new[] { "-v", "error", "-nostdin", "-i", file, "-vn", "-f", "wav", "-acodec", "pcm_f32le", "-" }) start.ArgumentList.Add(argument);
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
            throw new InvalidOperationException("ffmpeg took longer than 2 minutes to decode it, so it was stopped.");
        }
        await copying;
        if (process.ExitCode != 0) throw new InvalidOperationException($"ffmpeg couldn't read it: {(await errors).Trim()}");
        return output.ToArray();
    }

    // RIFF WAV: PCM of 8, 16, 24 or 32 bits, or float of 32 or 64, plain or extensible. A WAV written
    // to a pipe, as ffmpeg's is, says no length, so its data runs to the end.
    private static Sound ReadWav(byte[] bytes)
    {
        if (bytes.Length < 12 || bytes[0] != 'R' || bytes[1] != 'I' || bytes[2] != 'F' || bytes[3] != 'F') throw new InvalidOperationException("It isn't a WAV file Agent Orange can read.");
        int format = 0, channels = 0, rate = 0, bits = 0;
        var at = 12;
        while (at + 8 <= bytes.Length)
        {
            var id = System.Text.Encoding.ASCII.GetString(bytes, at, 4);
            var length = BitConverter.ToUInt32(bytes, at + 4);
            var body = at + 8;
            if (id == "fmt ")
            {
                format = BitConverter.ToUInt16(bytes, body);
                channels = BitConverter.ToUInt16(bytes, body + 2);
                rate = BitConverter.ToInt32(bytes, body + 4);
                bits = BitConverter.ToUInt16(bytes, body + 14);
                if (format == 0xFFFE && length >= 40) format = BitConverter.ToUInt16(bytes, body + 24); // Its sub-format's first two bytes.
            }
            else if (id == "data")
            {
                if (channels == 0 || rate == 0) throw new InvalidOperationException("The WAV file's format comes after its sound, or is missing.");
                if (format is not (1 or 3)) throw new InvalidOperationException($"The WAV file is compressed (format {format}); export it as PCM or float.");
                var end = length == 0 || length == uint.MaxValue || body + length > bytes.Length ? bytes.Length : body + (int)length;
                var step = bits / 8;
                var frames = (end - body) / (step * channels);
                var read = new float[channels][];
                for (var c = 0; c < channels; c++) read[c] = new float[frames];
                for (var f = 0; f < frames; f++)
                {
                    for (var c = 0; c < channels; c++)
                    {
                        var p = body + (f * channels + c) * step;
                        read[c][f] = (format, bits) switch
                        {
                            (3, 32) => BitConverter.ToSingle(bytes, p),
                            (3, 64) => (float)BitConverter.ToDouble(bytes, p),
                            (1, 8) => (bytes[p] - 128) / 128f,
                            (1, 16) => BitConverter.ToInt16(bytes, p) / 32768f,
                            (1, 24) => ((bytes[p] | bytes[p + 1] << 8 | bytes[p + 2] << 16) << 8 >> 8) / 8388608f,
                            (1, 32) => BitConverter.ToInt32(bytes, p) / 2147483648f,
                            _ => throw new InvalidOperationException($"Agent Orange can't read {bits}-bit WAV sound."),
                        };
                    }
                }
                return new Sound(rate, bits, format == 3, read);
            }
            at = body + (int)Math.Min(length + (length & 1), (uint)(bytes.Length - body));
            if (length == uint.MaxValue) break;
        }
        throw new InvalidOperationException("The WAV file has no sound in it.");
    }

    private static string Db(double amplitude) => amplitude <= 1e-10 ? "-inf" : $"{20 * Math.Log10(amplitude):0.0}";

    private static string Seconds(double seconds) => seconds < 10 ? $"{seconds:0.00} s" : $"{seconds:0.0} s";

    private static AssetCheck Measure(Sound sound, string keptPath, long size, string sha256)
    {
        var checks = new List<AssetCheckItem>();
        void Add(string id, string name, string result, string detail) => checks.Add(new AssetCheckItem(id, name, result, detail));
        var rate = sound.Rate;
        var frames = sound.Frames;
        var duration = frames / (double)rate;

        // Peak, and clipping: three or more samples in a row at full scale.
        double peak = 0;
        var clipRuns = 0;
        var firstClip = -1;
        foreach (var channel in sound.Channels)
        {
            var run = 0;
            for (var i = 0; i < channel.Length; i++)
            {
                var a = Math.Abs(channel[i]);
                if (a > peak) peak = a;
                if (a >= 0.999f)
                {
                    if (++run == 3)
                    {
                        clipRuns++;
                        if (firstClip < 0 || i < firstClip) firstClip = i;
                    }
                }
                else run = 0;
            }
        }
        if (peak < 0.001)
        {
            Add("silent", "Has sound", "fail", $"It's silent: its loudest sample is {Db(peak)} dBFS.");
            return Done();
        }
        Add("silent", "Has sound", "pass", $"Its loudest sample is {Db(peak)} dBFS.");
        Add("clipping", "No clipping", clipRuns > 0 ? "fail" : "pass",
            clipRuns > 0 ? $"It hits full scale {clipRuns} {(clipRuns == 1 ? "time" : "times")}, first at {Seconds(firstClip / (double)rate)}: it was too loud before it was saved, and distorts there. Bring it down and export again." : "It never hits full scale.");

        // True peak: the wave between the samples, which a player's converter draws, can go past the samples.
        var truePeak = TruePeak(sound, peak);
        Add("true_peak", "Headroom", truePeak > Math.Pow(10, -1 / 20.0) ? "warn" : "pass",
            truePeak > Math.Pow(10, -1 / 20.0) ? $"Its true peak is {Db(truePeak)} dBTP, over -1: it can distort once it's compressed for the game or mixed with other sounds. Leave a decibel of headroom." : $"Its true peak is {Db(truePeak)} dBTP.");

        // DC offset: the wave sits off the centre line.
        var offsets = sound.Channels.Select(channel => channel.Average(x => (double)x)).ToList();
        var offset = offsets.Max(Math.Abs);
        Add("dc", "Centred", offset > 0.005 ? "warn" : "pass",
            offset > 0.005 ? $"The wave sits {offset * 100:0.0}% off centre (DC offset), which wastes headroom and clicks where it starts and stops. Filter it out." : "The wave is centred.");

        // Clicks: sudden energy at the top of the range, much louder than what's around it.
        var clicks = Clicks(sound);
        Add("clicks", "No clicks", clicks.Count > 0 ? "warn" : "pass",
            clicks.Count > 0 ? $"Sudden clicks at {string.Join(", ", clicks.Take(6).Select(Seconds))}{(clicks.Count > 6 ? $" and {clicks.Count - 6} more" : "")}. Fine at the start of a hit; otherwise an edit or a glitch to fix." : "No sudden clicks.");

        // Starting and stopping: silence before and after, and a cut that isn't faded.
        const float quiet = 0.00316f; // -50 dBFS
        var first = Enumerable.Range(0, frames).FirstOrDefault(i => sound.Channels.Any(channel => Math.Abs(channel[i]) > quiet), frames);
        var last = Enumerable.Range(0, frames).Reverse().FirstOrDefault(i => sound.Channels.Any(channel => Math.Abs(channel[i]) > quiet), 0);
        var lead = first / (double)rate;
        var tail = (frames - 1 - last) / (double)rate;
        var ends = new List<string>();
        if (lead > 0.2) ends.Add($"starts after {Seconds(lead)} of silence, so it plays late");
        if (tail > 1.5) ends.Add($"ends with {Seconds(tail)} of silence");
        Add("trim", "Trimmed", ends.Count > 0 ? "warn" : "pass", ends.Count > 0 ? $"It {string.Join(" and ", ends)}. Trim it unless the pause is wanted." : "No long silence at either end.");
        var cutStart = sound.Channels.Any(channel => Math.Abs(channel[0]) > 0.05f);
        var cutEnd = sound.Channels.Any(channel => Math.Abs(channel[^1]) > 0.05f);
        Add("abrupt", "Starts and ends cleanly", cutStart || cutEnd ? "warn" : "pass",
            cutStart || cutEnd ? $"It {(cutStart && cutEnd ? "starts and ends" : cutStart ? "starts" : "ends")} mid-wave, which clicks{(cutEnd ? ", and a loop won't join smoothly unless the other end matches" : "")}. Add a short fade." : "It starts and ends near silence.");

        // Stereo: balance, and what cancels when it's played in mono.
        if (sound.Channels.Length == 2)
        {
            double l2 = 0, r2 = 0, lr = 0;
            var left = sound.Channels[0];
            var right = sound.Channels[1];
            for (var i = 0; i < frames; i++)
            {
                l2 += left[i] * (double)left[i];
                r2 += right[i] * (double)right[i];
                lr += left[i] * (double)right[i];
            }
            var balance = 10 * Math.Log10((l2 + 1e-12) / (r2 + 1e-12));
            var correlation = lr / Math.Sqrt(l2 * r2 + 1e-24);
            var said = new List<string>();
            var result = "pass";
            if (Math.Abs(balance) > 3) { said.Add($"the {(balance > 0 ? "left" : "right")} side is {Math.Abs(balance):0.0} dB louder"); result = "warn"; }
            if (correlation < 0) { said.Add($"the sides work against each other (correlation {correlation:0.00}), so parts of it cancel in mono"); result = "warn"; }
            else if (correlation > 0.999) { said.Add("both sides are the same, so it could be mono at half the size"); result = "warn"; }
            Add("stereo", "Stereo", result, said.Count > 0 ? $"In stereo, {string.Join("; ", said)}." : $"Balanced, correlation {correlation:0.00}.");
        }

        // Loudness, as streaming and broadcast measure it; game targets vary, so only the far ends warn.
        var lufs = Loudness(sound);
        if (lufs is { } loud)
        {
            var odd = loud > -9 ? $"very loud ({loud:0.0} LUFS)" : loud < -35 ? $"very quiet ({loud:0.0} LUFS)" : null;
            Add("loudness", "Loudness", odd is null ? "pass" : "warn", odd is null ? $"{loud:0.0} LUFS." : $"It's {odd} beside most game audio, which sits around -14 to -24 LUFS. Make sure it's meant to be.");
        }
        return Done();

        AssetCheck Done()
        {
            var layout = sound.Channels.Length switch { 1 => "mono", 2 => "stereo", var n => $"{n} channels" };
            var about = $"{Seconds(duration)}, {rate} Hz, {layout}, {sound.Bits}-bit{(sound.Float ? " float" : "")}";
            return new AssetCheck(keptPath, size, sha256, DateTimeOffset.UtcNow, "Agent Orange", 0, 0, null, checks, about);
        }
    }

    // The largest value of the wave between samples, found four times finer near the loud ones.
    private static double TruePeak(Sound sound, double peak)
    {
        const int taps = 16;
        var best = peak;
        var kernel = new double[3][];
        for (var phase = 1; phase <= 3; phase++)
        {
            kernel[phase - 1] = new double[taps * 2];
            for (var k = -taps + 1; k <= taps; k++)
            {
                var x = k - phase / 4.0;
                var sinc = Math.Abs(x) < 1e-9 ? 1 : Math.Sin(Math.PI * x) / (Math.PI * x);
                var window = 0.5 + 0.5 * Math.Cos(Math.PI * x / taps);
                kernel[phase - 1][k + taps - 1] = sinc * window;
            }
        }
        foreach (var channel in sound.Channels)
        {
            for (var i = taps; i < channel.Length - taps; i++)
            {
                if (Math.Abs(channel[i]) < peak * 0.5) continue;
                for (var phase = 0; phase < 3; phase++)
                {
                    double sum = 0;
                    var weights = kernel[phase];
                    for (var k = 0; k < weights.Length; k++) sum += channel[i - taps + 1 + k] * weights[k];
                    if (Math.Abs(sum) > best) best = Math.Abs(sum);
                }
            }
        }
        return best;
    }

    // Moments where the top of the range jumps far above its own surroundings, in seconds.
    private static List<double> Clicks(Sound sound)
    {
        var rate = sound.Rate;
        var (b, a) = Biquad.HighPass(Math.Min(14000, rate * 0.4), rate);
        var window = Math.Max(16, rate / 100);
        var found = new SortedSet<double>();
        foreach (var channel in sound.Channels)
        {
            var high = Biquad.Run(channel, b, a);
            var energy = new double[high.Length + 1];
            for (var i = 0; i < high.Length; i++) energy[i + 1] = energy[i] + high[i] * (double)high[i];
            for (var i = 0; i < high.Length; i++)
            {
                var e = Math.Abs(high[i]);
                if (e <= 0.004) continue;
                var from = Math.Max(0, i - window / 2);
                var to = Math.Min(high.Length, i + window / 2);
                var local = Math.Sqrt((energy[to] - energy[from]) / (to - from)) + 1e-5;
                if (e / local > 9.5) found.Add(Math.Round(i / (double)rate / 0.05) * 0.05);
            }
        }
        return [.. found];
    }

    // Integrated loudness, ITU-R BS.1770: K-weighted, 400 ms blocks overlapping by 75%, gated at
    // -70 LUFS and then 10 LU under the blocks' own level. Null for sound under one block long.
    private static double? Loudness(Sound sound)
    {
        var rate = sound.Rate;
        var block = (int)(rate * 0.4);
        var hop = block / 4;
        if (sound.Frames < block) return null;
        var (b1, a1) = Biquad.Shelf(rate);
        var (b2, a2) = Biquad.HighPass(38.13547087602444, rate, 0.5003270373238773);
        var weighted = sound.Channels.Take(5).Select(channel => Biquad.Run(Biquad.Run(channel, b1, a1), b2, a2)).ToList();
        var powers = new List<double>();
        for (var start = 0; start + block <= sound.Frames; start += hop)
        {
            double sum = 0;
            foreach (var channel in weighted)
            {
                double z = 0;
                for (var i = start; i < start + block; i++) z += channel[i] * (double)channel[i];
                sum += z / block;
            }
            powers.Add(sum);
        }
        static double ToLufs(double power) => -0.691 + 10 * Math.Log10(power + 1e-20);
        var above = powers.Where(power => ToLufs(power) > -70).ToList();
        if (above.Count == 0) return null;
        var relative = ToLufs(above.Average()) - 10;
        var gated = above.Where(power => ToLufs(power) > relative).ToList();
        return gated.Count == 0 ? null : ToLufs(gated.Average());
    }

    // Time across, frequency up on a log scale from 40 Hz, colour for level: each channel's power,
    // averaged, so sides that cancel each other in a mono mix still show.
    private static byte[] Spectrogram(Sound sound)
    {
        const int width = 900, height = 260, size = 2048;
        var frames = sound.Frames;
        var top = Math.Min(16000.0, sound.Rate / 2.0);
        var pixels = new byte[width * height * 3];
        var window = Enumerable.Range(0, size).Select(i => 0.5 - 0.5 * Math.Cos(2 * Math.PI * i / (size - 1))).ToArray();
        var spectrum = new Complex[size];
        var power = new double[size / 2];
        for (var x = 0; x < width; x++)
        {
            var centre = (long)x * frames / width;
            Array.Clear(power);
            foreach (var channel in sound.Channels)
            {
                for (var i = 0; i < size; i++)
                {
                    var at = centre - size / 2 + i;
                    spectrum[i] = new Complex(at >= 0 && at < frames ? channel[at] * window[i] : 0, 0);
                }
                Fft(spectrum);
                for (var k = 0; k < power.Length; k++) power[k] += spectrum[k].Magnitude * spectrum[k].Magnitude / sound.Channels.Length;
            }
            for (var y = 0; y < height; y++)
            {
                var hz = 40 * Math.Pow(top / 40, 1 - y / (double)(height - 1));
                var bin = Math.Clamp((int)Math.Round(hz / sound.Rate * size), 1, size / 2 - 1);
                var level = 20 * Math.Log10(Math.Sqrt(power[bin]) / (size / 4.0) + 1e-9);
                var (r, g, b) = Inferno(Math.Clamp((level + 105) / 75, 0, 1));
                var p = (y * width + x) * 3;
                pixels[p] = r;
                pixels[p + 1] = g;
                pixels[p + 2] = b;
            }
        }
        var image = BitmapSource.Create(width, height, 96, 96, PixelFormats.Rgb24, null, pixels, width * 3);
        image.Freeze();
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(image));
        using var stream = new MemoryStream();
        encoder.Save(stream);
        return stream.ToArray();
    }

    private static void Fft(Complex[] data)
    {
        var n = data.Length;
        for (int i = 1, j = 0; i < n; i++)
        {
            var bit = n >> 1;
            for (; (j & bit) != 0; bit >>= 1) j ^= bit;
            j ^= bit;
            if (i < j) (data[i], data[j]) = (data[j], data[i]);
        }
        for (var length = 2; length <= n; length <<= 1)
        {
            var angle = -2 * Math.PI / length;
            var step = new Complex(Math.Cos(angle), Math.Sin(angle));
            for (var i = 0; i < n; i += length)
            {
                var w = Complex.One;
                for (var k = 0; k < length / 2; k++)
                {
                    var u = data[i + k];
                    var v = data[i + k + length / 2] * w;
                    data[i + k] = u + v;
                    data[i + k + length / 2] = u - v;
                    w *= step;
                }
            }
        }
    }

    // A few stops of matplotlib's inferno, from black through purple and orange to pale yellow.
    private static (byte, byte, byte) Inferno(double t)
    {
        (double, double, double)[] stops = [(0, 0, 4), (40, 11, 84), (101, 21, 110), (159, 42, 99), (212, 72, 66), (245, 125, 21), (250, 193, 39), (252, 255, 164)];
        var at = t * (stops.Length - 1);
        var i = Math.Min((int)at, stops.Length - 2);
        var f = at - i;
        var (r0, g0, b0) = stops[i];
        var (r1, g1, b1) = stops[i + 1];
        return ((byte)(r0 + (r1 - r0) * f), (byte)(g0 + (g1 - g0) * f), (byte)(b0 + (b1 - b0) * f));
    }

    private static class Biquad
    {
        public static (double[] B, double[] A) HighPass(double cutoff, int rate, double q = 0.7071067811865476)
        {
            var w = Math.Tan(Math.PI * cutoff / rate);
            var norm = 1 / (1 + w / q + w * w);
            return ([norm, -2 * norm, norm], [1, 2 * (w * w - 1) * norm, (1 - w / q + w * w) * norm]);
        }

        // BS.1770's first stage: a high shelf of about +4 dB from 1.5 kHz, for any sample rate.
        public static (double[] B, double[] A) Shelf(int rate)
        {
            const double gain = 3.99984385397, q = 0.7071752369554193, centre = 1681.9744509555319;
            var k = Math.Tan(Math.PI * centre / rate);
            var vh = Math.Pow(10, gain / 20);
            var vb = Math.Pow(vh, 0.499666774155);
            var a0 = 1 + k / q + k * k;
            return ([(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0], [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]);
        }

        public static float[] Run(float[] x, double[] b, double[] a)
        {
            var y = new float[x.Length];
            double x1 = 0, x2 = 0, y1 = 0, y2 = 0;
            for (var i = 0; i < x.Length; i++)
            {
                var value = b[0] * x[i] + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2;
                x2 = x1;
                x1 = x[i];
                y2 = y1;
                y1 = value;
                y[i] = (float)value;
            }
            return y;
        }
    }
}
