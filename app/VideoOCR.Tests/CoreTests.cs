using System.Diagnostics;
using System.Text.Json.Nodes;
using Microsoft.VisualStudio.TestTools.UnitTesting;
using VideoOCR.Core;

namespace VideoOCR.Tests;

[TestClass]
public class CoreTests
{
    static async Task<(EngineClient, JsonObject)> HelloAsync()
    {
        var engine = new EngineClient(Fixture.Python, [Fixture.FakeHost], Path.Combine(Fixture.NewFolder(), "engine.log"));
        engine.Listen();
        return (engine, await engine.AskAsync("hello", new() { ["protocol"] = EngineClient.Protocol }));
    }

    [TestMethod]
    public async Task DefaultsAreTheEnginesOwn()
    {
        var (engine, hello) = await HelloAsync();
        using (engine)
        {
            var want = hello["defaults"]!.AsObject();
            var got = new ScanForm().ToConfig();
            foreach (var (name, value) in got)
                Assert.IsTrue(want.ContainsKey(name) && JsonNode.DeepEquals(Plain(want[name]), Plain(value)), $"{name}: engine {want[name]}, app {value}");
        }
        static JsonNode? Plain(JsonNode? n) => n is JsonValue v && double.TryParse(v.ToJsonString(), out var d) ? JsonValue.Create(d) : n is null ? null : JsonNode.Parse(n.ToJsonString());
    }

    [TestMethod]
    public async Task AnotherProtocolIsRefused()
    {
        var (engine, _) = await HelloAsync();
        using (engine)
            await Assert.ThrowsExactlyAsync<EngineException>(() => engine.AskAsync("hello", new() { ["protocol"] = 99 }));
    }

    [TestMethod]
    public async Task ShutdownLeavesNoProcess()
    {
        var (engine, _) = await HelloAsync();
        using var process = Process.GetProcessById(engine.ProcessId);
        bool died = false;
        engine.Died += () => died = true;
        await engine.ShutdownAsync();
        Assert.IsTrue(process.WaitForExit(5000));
        Assert.IsFalse(died, "asked to stop is not a crash");
        await Assert.ThrowsExactlyAsync<EngineException>(() => engine.AskAsync("hello"));
    }

    [TestMethod]
    public async Task ACrashIsReportedAndAnswersWhoIsWaiting()
    {
        var (engine, _) = await HelloAsync();
        using (engine)
        {
            var died = new TaskCompletionSource();
            engine.Died += died.SetResult;
            Process.GetProcessById(engine.ProcessId).Kill();
            await died.Task.WaitAsync(TimeSpan.FromSeconds(5));
            await Assert.ThrowsExactlyAsync<EngineException>(() => engine.AskAsync("hello"));
        }
    }

    [TestMethod]
    [DataRow(0, "00:00")]
    [DataRow(9.5, "00:09.5")]
    [DataRow(75, "01:15")]
    [DataRow(1.433, "00:01.433")]
    [DataRow(59.9996, "01:00")]
    [DataRow(6000, "100:00")]
    public void TimeLabels(double seconds, string want) => Assert.AreEqual(want, Reading.Label(seconds));

    [TestMethod]
    public void SortRules()
    {
        Reading R(double t, string text, double? conf, int flags, string corr = "") =>
            new() { Time = t, Text = text, Confidence = conf, Flags = [.. Enumerable.Repeat("x", flags)], Correction = corr };
        List<Reading> rows = [R(0, "9.0", 0.9, 0), R(1, "??", null, 2), R(2, "10.0", 0.5, 1, "10.1"), R(3, "9.0", 0.9, 1)];
        string Order(string by, bool flagged = false, bool reverse = false) =>
            string.Concat(ReviewOrder.Apply(rows, flagged, by, reverse).Select(r => r.Time));
        Assert.AreEqual("0123", Order("t"));
        Assert.AreEqual("0321", Order("Model reading"), "as numbers, unreadable last");
        Assert.AreEqual("2031", Order("Conf"), "N/A last");
        Assert.AreEqual("1230", Order("Flags"), "most first");
        Assert.AreEqual("2013", Order("Correction"), "corrected first");
        Assert.AreEqual("321", Order("t", flagged: true, reverse: true));
    }

    [TestMethod]
    public void DroppedFiles()
    {
        var folder = Directory.CreateDirectory(Path.Combine(Fixture.NewFolder(), "with spaces é° [1]")).FullName;
        string Make(string name) { var p = Path.Combine(folder, name); File.WriteAllText(p, ""); return p; }
        string one = Make("one.mp4"), two = Make("TWO é°.MOV"), three = Make("[3] a b.mkv"), four = Make("4.avi"), text = Make("notes.txt");
        var tricky = Directory.CreateDirectory(Path.Combine(folder, "a folder.mp4")).FullName;
        List<string> list = [];
        Assert.IsEmpty(VideoList.Add(list, [one]));
        Assert.IsEmpty(VideoList.Add(list, [two, three, four]), "several at once");
        Assert.IsEmpty(VideoList.Add(list, [one, two.ToUpperInvariant()]), "again: once is enough, and nothing to complain about");
        CollectionAssert.AreEqual(new[] { one, two, three, four }, list);
        CollectionAssert.AreEqual(new[] { text, folder, tricky, "in a zip.mp4", Path.Combine(folder, "gone.mp4") },
            VideoList.Add(list, [text, folder, tricky, "in a zip.mp4", Path.Combine(folder, "gone.mp4")]));
        Assert.HasCount(4, list);
        CollectionAssert.AreEqual(new[] { one, two, three, four, text }, VideoList.Merge(list, [two.ToLowerInvariant(), text]), "dropped, then picked, each once");
    }

    [TestMethod]
    public void FoldersAreCleaned()
    {
        Assert.AreEqual(@"D:\Lab\Videos", AppSettings.CleanFolder("  \"D:\\Lab\\Videos\" "));
        var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        Assert.AreEqual(home + @"\Videos", AppSettings.CleanFolder(@"~\Videos"));
        Assert.AreEqual(home + @"\Videos", AppSettings.CleanFolder(@"%USERPROFILE%\Videos"));
        Assert.AreEqual(@"C:\App\models", AppSettings.FullPath(@"C:\App", "models"));
        Assert.AreEqual(@"D:\M", AppSettings.FullPath(@"C:\App", @"D:\M"));
    }

    [TestMethod]
    public void SettingsFileKeepsV9sKeys()
    {
        var file = Path.Combine(Fixture.NewFolder(), "ui_settings.json");
        Assert.AreEqual("dark", AppSettings.Load(file).Theme, "no file");
        File.WriteAllText(file, "{broken");
        Assert.AreEqual("Outputs", AppSettings.Load(file).OutputsDir, "broken file");
        File.WriteAllText(file, """{"outputs_dir": null}""");
        Assert.AreEqual("Outputs", AppSettings.Load(file).OutputsDir, "a null");
        File.WriteAllText(file, """{"theme": "light", "live_open": false}"""); // written before the progress row
        Assert.AreEqual(("light", false, true), (AppSettings.Load(file).Theme, AppSettings.Load(file).LiveOpen, AppSettings.Load(file).ProgressOpen));
        new AppSettings { InputDir = @"D:\é", Theme = "light", LiveOpen = false }.Save(file);
        CollectionAssert.AreEquivalent(new[] { "input_dir", "outputs_dir", "models_dir", "theme", "live_open", "progress_open" },
            JsonNode.Parse(File.ReadAllText(file))!.AsObject().Select(p => p.Key).ToArray());
        Assert.AreEqual((@"D:\é", "light", false), (AppSettings.Load(file).InputDir, AppSettings.Load(file).Theme, AppSettings.Load(file).LiveOpen));
    }

    [TestMethod]
    public void OneFolderHoweverItIsWritten()
    {
        Assert.AreEqual(@"D:\a\b", AppSettings.PlainFolder(@"\\?\D:\a\b"));
        Assert.AreEqual(@"\\server\share\a", AppSettings.PlainFolder(@"\\?\UNC\server\share\a"));
        Assert.AreEqual(@"D:\a", AppSettings.PlainFolder(@"D:\a"));
        Assert.IsTrue(AppSettings.SameFolder(@"D:\Lab\Outputs\", @"\\?\d:\lab\x\..\outputs"));
        Assert.IsFalse(AppSettings.SameFolder(@"D:\Lab\Outputs", @"D:\Lab\Outputs2"));
    }

    [TestMethod]
    public void ProgressArithmetic()
    {
        Assert.AreEqual(0.25, ScanProgress.Overall(0.5, 0, secondOpinion: true));
        Assert.AreEqual(0.75, ScanProgress.Overall(1, 0.5, secondOpinion: true));
        Assert.AreEqual(0.5, ScanProgress.Overall(0.5, 0, secondOpinion: false));
        Assert.AreEqual((0.0, 1.0), (ScanProgress.Fraction(3, 0), ScanProgress.Fraction(98, 97)));
        Assert.AreEqual((99, 100, 0), (ScanProgress.Percent(0.999), ScanProgress.Percent(1), ScanProgress.Percent(0)));

        var pace = new Pace();
        pace.Add(1, 30); // the model load before the first reading does not count
        for (int i = 2; i <= 4; i++) pace.Add(i, 30 + 2 * (i - 1));
        Assert.IsNull(pace.PerFrame, "too few frames to say");
        pace.Add(5, 38);
        Assert.AreEqual(2.0, pace.PerFrame);

        var cached = new Pace(); // from the cache: all in the same instant, then real reads
        for (int i = 1; i <= 100; i++) cached.Add(i, 1);
        Assert.AreEqual(0.0, cached.PerFrame);
        cached.Add(101, 3);
        Assert.AreEqual(2.0, cached.PerFrame, "the first real read already counts alone");
        for (int i = 102; i <= 140; i++) cached.Add(i, 1 + 2 * (i - 100));
        Assert.AreEqual(2.0, cached.PerFrame, "only the latest readings count");
    }

    [TestMethod]
    [DataRow(null, "")]
    [DataRow(0.0, "Less than a minute left")]
    [DataRow(59.0, "Less than a minute left")]
    [DataRow(61.0, "About 1 min left")]
    [DataRow(125.0, "About 2 min left")]
    [DataRow(3590.0, "About 1 h left")]
    [DataRow(3900.0, "About 1 h 5 min left")]
    [DataRow(-1.0, "")]
    [DataRow(1e9, "")]
    [DataRow(double.NaN, "")]
    [DataRow(double.PositiveInfinity, "")]
    public void TimeLeftWording(double? seconds, string want) => Assert.AreEqual(want, ScanProgress.TimeLeft(seconds));

    [TestMethod]
    public void OneModelCannotCheckItself()
    {
        var form = new ScanForm { LocalJudge = "qwen3.5-9b" };
        Assert.IsNotNull(form.Problem());
        Assert.IsNull((form with { Judge = false }).Problem());
        Assert.IsNull((form with { ChecksEnabled = false }).Problem());
        Assert.IsNotNull((new ScanForm { Remote = true, RemoteReader = "a", RemoteJudge = " A " }).Problem());
        Assert.IsNull(new ScanForm().Problem());
    }
}
