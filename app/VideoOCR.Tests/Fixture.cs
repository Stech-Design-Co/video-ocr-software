using System.Diagnostics;
using Microsoft.VisualStudio.TestTools.UnitTesting;

[assembly: Parallelize(Workers = 4, Scope = ExecutionScope.MethodLevel)] // each window has a home folder of its own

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

    /// <summary>A finished run (tests/fixtures/make_run.py), last changed `age` seconds ago.</summary>
    public static string MakeRun(string root, string name, int age = 0, bool partial = false)
    {
        Run(Python, Path.Combine(Repo, "tests", "fixtures", "make_run.py"), root, name, age.ToString(), partial ? "partial" : "full");
        return Path.Combine(root, name);
    }

    /// <summary>A 5 fps video of plain grey seconds; the fake models read the brightness.</summary>
    public static string Video(string folder, string name = "clip.mp4")
    {
        var path = Path.Combine(folder, name);
        File.Copy(Clip.Value, path);
        return path;
    }

    /// <summary>A 20 s .avi with its last 40% cut off: it opens, stops early and gives no error.</summary>
    public static void CutVideo(string path) => Run(Python, "-c",
        "import sys; sys.path[:0] = sys.argv[1:3]; from pathlib import Path; from test_pipeline import make_cut_video; make_cut_video(Path(sys.argv[3]))",
        Path.Combine(Repo, "modules"), Path.Combine(Repo, "tests"), path);

    static readonly Lazy<string> Clip = new(() => // made once: every test wants the same one
    {
        var path = Path.Combine(NewFolder(), "clip.mp4");
        Run(Python, "-c", "import sys; sys.path[:0] = sys.argv[1:3]; from pathlib import Path; from test_pipeline import make_video; make_video(Path(sys.argv[3]))",
            Path.Combine(Repo, "modules"), Path.Combine(Repo, "tests"), path);
        return path;
    });
}
