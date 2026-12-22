using System.Diagnostics;
using Microsoft.VisualStudio.TestTools.UnitTesting;

[assembly: DoNotParallelize] // one window at a time

namespace VideoOCR.Tests;

/// <summary>The repo's Python with fake models (tests/fixtures/fake_host.py), and small made-up videos.</summary>
static class Fixture
{
    public static readonly string Repo = FindRepo();
    public static readonly string Python = Run("python", "-c", "import sys; print(sys.executable)").Trim();
    public static readonly string FakeHost = Path.Combine(Repo, "tests", "fixtures", "fake_host.py");

    static string FindRepo()
    {
        if (Environment.GetEnvironmentVariable("VIDEOOCR_REPO") is { Length: > 0 } set) return set;
        var d = new DirectoryInfo(AppContext.BaseDirectory);
        while (!File.Exists(Path.Combine(d.FullName, "modules", "host.py"))) d = d.Parent!;
        return d.FullName;
    }

    public static string Run(string exe, params string[] args)
    {
        using var p = Process.Start(new ProcessStartInfo(exe, args) { RedirectStandardOutput = true, UseShellExecute = false, CreateNoWindow = true })!;
        var text = p.StandardOutput.ReadToEnd();
        p.WaitForExit();
        return text;
    }

    public static string NewFolder() => Directory.CreateTempSubdirectory("videoocr-").FullName;

    /// <summary>A 5 fps video of plain grey seconds; the fake models read the brightness.</summary>
    public static string Video(string folder, string name = "clip.mp4", int seconds = 4)
    {
        var path = Path.Combine(folder, name);
        Run(Python, "-c", "import sys; sys.path[:0] = sys.argv[1:3]; from pathlib import Path; from test_pipeline import make_video; make_video(Path(sys.argv[3]), seconds=int(sys.argv[4]))",
            Path.Combine(Repo, "modules"), Path.Combine(Repo, "tests"), path, seconds.ToString());
        return path;
    }
}
