using System.Diagnostics;
using System.Text.Json.Nodes;
using System.Windows.Automation;
using Microsoft.VisualStudio.TestTools.UnitTesting;
using VideoOCR.Core;

namespace VideoOCR.Tests;

/// <summary>The real window on the fake engine, driven through UI Automation: works on a locked screen too.</summary>
[TestClass]
public partial class WindowTests
{
    static readonly string AppFolder = Environment.GetEnvironmentVariable("VIDEOOCR_APP")
        ?? Path.Combine(Fixture.Repo, "app", "VideoOCR.App", "bin", "Release", "net10.0-windows10.0.19041.0", "win-x64");
    string EngineLog => Path.Combine(_tmp, "engine.log");
    string SettingsFile => Path.Combine(_tmp, "ui_settings.json");

    string _tmp = "";
    Process _app = null!;
    AutomationElement _window = null!;
    string _downloadStep = "0.1", _loadTime = "0";
    string? _engineCommand; // null: the fake engine as it is

    // --- driving the window ---
    void Launch(AppSettings? saved = null)
    {
        _tmp = Fixture.NewFolder();
        Directory.CreateDirectory(Path.Combine(_tmp, "in"));
        Directory.CreateDirectory(Path.Combine(_tmp, "models"));
        saved ??= new();
        (saved.InputDir, saved.OutputsDir, saved.ModelsDir) = (Path.Combine(_tmp, "in"), Path.Combine(_tmp, "out"), Path.Combine(_tmp, "models"));
        Fixture.Video(saved.InputDir, "clip é.mp4");
        saved.Save(SettingsFile);
        Start();
    }

    Process StartProcess() => Process.Start(new ProcessStartInfo(Path.Combine(AppFolder, "VideoOCR-Steady-tryout.exe"))
    {
        UseShellExecute = false,
        Environment = { ["VIDEOOCR_ENGINE"] = _engineCommand ?? $"{Fixture.Python}|{Fixture.FakeHost}", ["VIDEOOCR_HOME"] = _tmp, ["FAKE_DOWNLOAD_STEP"] = _downloadStep, ["FAKE_LOAD_TIME"] = _loadTime },
    })!;

    void Start()
    {
        _app = StartProcess();
        _window = Wait("the window", () => AutomationElement.RootElement.FindFirst(TreeScope.Children, new AndCondition(
            new PropertyCondition(AutomationElement.ProcessIdProperty, _app.Id), new PropertyCondition(AutomationElement.NameProperty, "Video OCR - Steady try-out"))));
        Wait("Start to be on", () => Enabled("StartButton"));
    }

    [TestCleanup]
    public void Close()
    {
        if (_app is { HasExited: false }) _app.Kill();
        _app?.Dispose();
    }

    static T Wait<T>(string what, Func<T?> look, int seconds = 15) where T : class
    {
        for (var t = Stopwatch.StartNew(); t.Elapsed.TotalSeconds < seconds; Thread.Sleep(50))
        {
            try { if (look() is { } found) return found; }
            catch (ElementNotAvailableException) { }
        }
        throw new TimeoutException($"Waited {seconds} s for {what}");
    }

    static void Wait(string what, Func<bool> look, int seconds = 15) => Wait(what, () => look() ? "" : null, seconds);

    AutomationElement? Look(string id) => _window.FindFirst(TreeScope.Descendants, new PropertyCondition(AutomationElement.AutomationIdProperty, id));
    AutomationElement Get(string id) => Wait(id, () => Look(id));
    AutomationElement Named(string name, AutomationElement? inside = null) =>
        Wait(name, () => (inside ?? _window).FindFirst(TreeScope.Descendants, new PropertyCondition(AutomationElement.NameProperty, name)));
    static T Pattern<T>(AutomationElement e, AutomationPattern p) where T : class => (T)e.GetCurrentPattern(p);

    bool Enabled(string id) => Look(id)?.Current.IsEnabled == true;
    string Text(string id) => Look(id)?.Current.Name ?? "";
    static void Press(AutomationElement e) => Pattern<InvokePattern>(e, InvokePattern.Pattern).Invoke();
    void Press(string id) => Press(Wait(id + " to be on", () => Look(id) is { Current.IsEnabled: true } e ? e : null));
    void Type(string id, string text) => Pattern<ValuePattern>(Get(id), ValuePattern.Pattern).SetValue(text);
    void Number(string id, double n) => Pattern<RangeValuePattern>(Get(id), RangeValuePattern.Pattern).SetValue(n);
    void Flip(string id) => Pattern<TogglePattern>(Get(id), TogglePattern.Pattern).Toggle();
    void Page(string id) => Pattern<SelectionItemPattern>(Get(id), SelectionItemPattern.Pattern).Select();
    void Expand(string id) => Pattern<ExpandCollapsePattern>(Get(id), ExpandCollapsePattern.Pattern).Expand();

    /// <summary>One of a group of radio buttons, by how its text starts.</summary>
    void Radio(string id, string start)
    {
        var button = Wait($"{id}: {start}", () => Get(id).FindAll(TreeScope.Descendants, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.RadioButton))
            .Cast<AutomationElement>().FirstOrDefault(b => b.Current.Name.StartsWith(start)));
        Pattern<SelectionItemPattern>(button, SelectionItemPattern.Pattern).Select();
    }

    void Choose(string id, string item)
    {
        var box = Get(id);
        Pattern<ExpandCollapsePattern>(box, ExpandCollapsePattern.Pattern).Expand();
        var found = Wait($"{id}: {item}", () => _window.FindAll(TreeScope.Descendants, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem))
            .Cast<AutomationElement>().FirstOrDefault(i => i.Current.Name == item && i.Current.ClassName == "ComboBoxItem"));
        Pattern<SelectionItemPattern>(found, SelectionItemPattern.Pattern).Select();
        try { Pattern<ExpandCollapsePattern>(box, ExpandCollapsePattern.Pattern).Collapse(); }
        catch (InvalidOperationException) { } // choosing closed it
    }

    /// <summary>The folder's videos are behind a row that starts closed.</summary>
    void OpenVideos()
    {
        if (!On("PickRow")) Flip("PickRow");
    }

    void PickTheVideo()
    {
        OpenVideos();
        Pattern<SelectionItemPattern>(Wait("the video in the list", () => Look("PickRow") is null ? null : Get("Picked").FindFirst(TreeScope.Children,
        new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem))), SelectionItemPattern.Pattern).Select();
    }

    /// <summary>The last command of this name the window sent; the fake engine writes them to its log.</summary>
    JsonObject? Sent(string command)
    {
        using var f = new StreamReader(new FileStream(EngineLog, FileMode.Open, FileAccess.Read, FileShare.ReadWrite));
        return f.ReadToEnd().Split('\n').Where(l => l.StartsWith("COMMAND {")).Select(l => JsonNode.Parse(l[8..])!.AsObject())
            .LastOrDefault(m => (string?)m["cmd"] == command);
    }

    void SlowReads(double seconds)
    {
        Expand("More");
        Type("SystemPrompt", $"slow={seconds.ToString(System.Globalization.CultureInfo.InvariantCulture)}");
    }

    void ScanToTheEnd()
    {
        PickTheVideo();
        Press("StartButton");
        Wait("Done", () => Text("Status").StartsWith("Done in"), 40);
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool PrintWindow(IntPtr window, IntPtr canvas, uint flags);

    /// <summary>Whether a combo box draws its choice: UI Automation names the choice even when the box looks empty.</summary>
    bool ShowsItsChoice(string id)
    {
        var (w, box) = (_window.Current.BoundingRectangle, Get(id).Current.BoundingRectangle);
        using var picture = new System.Drawing.Bitmap((int)w.Width, (int)w.Height);
        using (var g = System.Drawing.Graphics.FromImage(picture))
        {
            var canvas = g.GetHdc();
            PrintWindow(_window.Current.NativeWindowHandle, canvas, 2);
            g.ReleaseHdc(canvas);
        }
        var (x, y) = ((int)(box.X - w.X), (int)(box.Bottom - w.Y - box.Height * 0.25)); // through the text, below the header
        var light = Enumerable.Range((int)(box.Width * 0.02), (int)(box.Width * 0.6)).Select(i => picture.GetPixel(x + i, y).GetBrightness()).ToList();
        return light.Max() - light.Min() > 0.3;
    }

    // --- tests ---
    [TestMethod]
    public void EveryControlReachesItsOwnSetting()
    {
        Launch();
        PickTheVideo();
        Type("FormatMask", "NNN.NN");
        foreach (var box in new[] { "AllowNegative", "Judge", "TemporalCheck", "RangeCheck" }) Flip(box);
        Number("RangeMin", -5.5);
        Number("RangeMax", 99.25);
        Radio("FrameSize", "768");
        Expand("More");
        Choose("LocalReader", "qwen3-vl-8b");
        Choose("LocalJudge", "qwen3.5-9b");
        Number("SamplesPerSecond", 2);
        Radio("SamplingMethod", "First");
        Choose("FilterName", "Contrast boost");
        Number("TemporalWindow", 7);
        Number("TemporalCutoff", 4.5);
        Flip("ChecksEnabled");
        Flip("FormatCheck");
        Type("SystemPrompt", "Say \"é\"");
        Press("SettingsButton");
        Flip("Remote");
        Type("BaseUrl", "http://127.0.0.1:9/v1");
        Type("RemoteReader", "reader-id");
        Type("RemoteJudge", "judge-id");
        Type("ApiKey", "not-a-real-key");
        Radio("JudgeSwap", "manual");
        Page("NavScan");
        Press("StartButton");
        var sent = Wait("scan.start", () => Sent("scan.start"));

        Assert.AreEqual("clip é.mp4", Path.GetFileName((string)sent["videos"]!.AsArray().Single()!));
        var want = new ScanForm
        {
            FormatMask = "NNN.NN", AllowNegative = true, Judge = false, TemporalCheck = false, RangeCheck = true, RangeMin = -5.5, RangeMax = 99.25,
            FrameLongSide = 768, LocalReader = "qwen3-vl-8b", LocalJudge = "qwen3.5-9b", SamplesPerSecond = 2, SamplingMethod = "first_frame",
            FilterName = "contrast", TemporalWindow = 7, TemporalCutoff = 4.5, ChecksEnabled = false, FormatCheck = false, SystemPrompt = "Say \"é\"",
            Remote = true, BaseUrl = "http://127.0.0.1:9/v1", RemoteReader = "reader-id", RemoteJudge = "judge-id", ApiKey = "not-a-real-key",
            JudgeSwapMode = "manual", OutputsDir = Path.Combine(_tmp, "out"), ModelsDir = Path.Combine(_tmp, "models"),
        }.ToConfig();
        var defaults = new ScanForm().ToConfig();
        foreach (var (name, value) in want)
        {
            Assert.AreEqual(value?.ToJsonString(), sent["config"]![name]?.ToJsonString(), name);
            Assert.AreNotEqual(defaults[name]?.ToJsonString(), value?.ToJsonString(), $"{name} was left at its default: this test would not notice a mix-up");
        }
        Assert.AreEqual(want.Count, sent["config"]!.AsObject().Count);
        Assert.IsFalse(File.ReadAllText(SettingsFile).Contains("not-a-real-key"));
    }

    [TestMethod]
    public void AScanFromStartToReview()
    {
        Launch();
        Press("StartButton");
        Wait("the hint", () => Text("Status") == "No video selected. Go to Scan a video and add one.");
        Page("NavScan");
        ScanToTheEnd();
        Assert.AreEqual("4", Text("ReadCount"));
        Assert.IsFalse(Text("LowConfidence") is "" or "–");
        Assert.IsNull(Look("CancelButton"));
        Assert.IsTrue(Enabled("StartButton") || Look("StartButton") is null);

        Press("ReviewButton");
        Flip("FlaggedOnly");
        Wait("all rows", () => Text("CountText") == "4 of 4 readings");
        var box = Named("Correction at 00:02");
        Pattern<ValuePattern>(box, ValuePattern.Pattern).SetValue("23.2");
        Wait("the count", () => Text("CorrectionCount").StartsWith("1 corrections"));
        // leaving the run asks first: Refresh, then cancel the question
        Press("RefreshButton");
        Press(Named("Cancel"));
        Press("SaveButton");
        Wait("saved", () => Text("Message").StartsWith("Saved 1 corrections"));
        Assert.AreEqual("00002", string.Concat(((JsonObject)Sent("runs.save_corrections")!["corrections"]!).Single().Key.Where(char.IsDigit)).PadLeft(5, '0'));
        Pattern<ValuePattern>(Named("Correction at 00:02"), ValuePattern.Pattern).SetValue("");
        Press("SaveButton");
        Wait("cleared", () => Text("Message").StartsWith("Saved 0 corrections"));
    }

    [TestMethod]
    public void CancelThenKeepThePartialResults()
    {
        Launch();
        SlowReads(1);
        PickTheVideo();
        Press("StartButton");
        Wait("a reading", () => Text("ReadCount") is not ("" or "0"));
        Page("NavScan");
        Assert.IsFalse(Enabled("StartButton"));
        Press("SettingsButton");
        Assert.IsFalse(Enabled("GpuButton"));
        Assert.IsFalse(Enabled("RemoveButton"));
        Page("NavLive");
        foreach (var id in new[] { "CancelButton", "SheetButton", "FolderButton", "ReviewButton" })
            Assert.IsFalse(Get(id).Current.IsOffscreen, $"{id} needs scrolling to be seen");
        Press("CancelButton");
        Wait("cancelled", () => Text("Status").StartsWith("Cancelled. Keep"));
        Press("SaveButton");
        Wait("saved", () => Text("Note").StartsWith("Saved PARTIAL results"));
        Assert.HasCount(1, Directory.GetFiles(Path.Combine(_tmp, "out"), "*_PARTIAL.xlsx", SearchOption.AllDirectories));
    }

    [TestMethod]
    public void TheNextVideoStartsWithAnEmptyTable()
    {
        Launch();
        Fixture.Video(Path.Combine(_tmp, "in"), "next.mp4");
        Press("RefreshButton");
        Wait("both videos", () => Videos().Count == 2);
        foreach (AutomationElement v in Videos()) Pattern<SelectionItemPattern>(v, SelectionItemPattern.Pattern).AddToSelection();
        SlowReads(0.8);
        Press("StartButton");
        var seen = new HashSet<string>();
        try { Wait("the second video", () => { seen.Add(Text("ProgressRow")); return Text("ProgressRow").Contains("(2 of 2)"); }, 30); }
        catch (TimeoutException) { Assert.Fail(string.Join("\n", seen) + "\n" + Sent("scan.start")); }
        int most = 0;
        Wait("Done", () =>
        {
            most = Math.Max(most, int.TryParse(Text("ReadCount"), out int n) ? n : 0);
            return Text("Status").StartsWith("Done in");
        }, 30);
        Assert.AreEqual(4, most);
    }

    AutomationElementCollection Videos()
    {
        OpenVideos();
        AutomationElementCollection Items() => Get("Picked").FindAll(TreeScope.Children, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem));
        Wait("the list to fill", () => Items().Count > 0); // it is drawn only once the row is open
        return Items();
    }

    [TestMethod]
    public void ManualSwapWaitsForContinue()
    {
        Launch();
        Press("SettingsButton");
        Flip("Remote");
        Radio("JudgeSwap", "manual");
        Page("NavScan");
        PickTheVideo();
        Press("StartButton");
        Wait("the pause", () => Text("Status").Contains("Load the second-opinion model"));
        Press("ContinueButton");
        Wait("Done", () => Text("Status").StartsWith("Done in"));
    }

    [TestMethod]
    public void ABrokenVideoShowsItsError()
    {
        Launch();
        foreach (var f in Directory.GetFiles(Path.Combine(_tmp, "in"))) File.WriteAllText(f, "not a video");
        PickTheVideo();
        Press("StartButton");
        Wait("the error", () => Text("Status").StartsWith("ERROR - RuntimeError"));
        Page("NavScan");
        Wait("Start to be on", () => Enabled("StartButton"));
    }

    [TestMethod]
    public void OneModelForBothIsRefused()
    {
        Launch();
        Expand("More");
        Choose("LocalJudge", "qwen3.5-9b");
        PickTheVideo();
        Press("StartButton");
        Wait("the message", () => Text("Problem").Contains("different model"));
        Assert.IsNull(Sent("scan.start"));
    }

    [TestMethod]
    public void EitherSideDyingLeavesNothingBehind()
    {
        Launch();
        SlowReads(2);
        PickTheVideo();
        Press("StartButton");
        Wait("a reading", () => Text("ReadCount") is not ("" or "0"));
        using (var engine = Engine()) engine.Kill();
        Wait("the banner", () => Enabled("RestartButton"));
        Page("NavReview");
        Named("The engine is not running."); // on the page itself; the sidebar's text has no full stop
        Press("RestartButton");
        Named("Nothing to see here!"); // Review looks again by itself
        Page("NavScan");
        Wait("Start to be on", () => Enabled("StartButton"));
        using var next = Engine();
        _app.Kill();
        Assert.IsTrue(next.WaitForExit(5000), "the engine outlived the app");
    }

    Process Engine() => Process.GetProcessById(int.Parse(Fixture.Run("powershell", "-NoProfile", "-Command",
        $"(Get-CimInstance Win32_Process -Filter 'ParentProcessId={_app.Id} and Name like \"python%\"').ProcessId").Trim()));

    [TestMethod]
    public void ClosingDuringAScanAsksFirst()
    {
        Launch();
        SlowReads(1);
        PickTheVideo();
        Press("StartButton");
        Wait("a reading", () => Text("ReadCount") is not ("" or "0"));
        Pattern<WindowPattern>(_window, WindowPattern.Pattern).Close();
        Press(Named("Keep scanning"));
        Thread.Sleep(300);
        Assert.IsFalse(_app.HasExited);
        Pattern<WindowPattern>(_window, WindowPattern.Pattern).Close();
        Press(Named("Stop and close"));
        Assert.IsTrue(_app.WaitForExit(10_000));
    }

    [TestMethod]
    public void ASecondStartOnlyShowsTheFirst()
    {
        Launch();
        using var second = StartProcess();
        Assert.IsTrue(second.WaitForExit(10_000));
        Assert.IsFalse(_app.HasExited);
        Assert.IsTrue(Enabled("StartButton"));
    }

    [TestMethod, DoNotParallelize] // it moves the keyboard focus
    public void SettingsAreSavedAndUsed()
    {
        Launch();
        Press("SettingsButton");
        var folder = Path.Combine(_tmp, "other");
        Directory.CreateDirectory(folder);
        Get("InputDir").SetFocus();
        Type("InputDir", $" \"{folder}\" ");
        Get("OutputsDir").SetFocus();
        Wait("saved", () => Text("FolderNote").StartsWith("Saved."));
        Radio("Theme", "Light");
        Wait("the theme", () => AppSettings.Load(SettingsFile).Theme == "light");
        Assert.AreEqual(folder, AppSettings.Load(SettingsFile).InputDir);

        Choose("ModelPick", "qwen3-vl-8b");
        Press("DownloadButton");
        Wait("progress", () => Text("ModelNote").Contains("of 10.0 GB"));
        Wait("the end", () => Text("ModelNote") == "qwen3-vl-8b downloaded.");
        Assert.AreEqual("qwen3-vl-8b", (string?)Sent("models.download")!["model"]);
        Press("RemoveButton");
        Press(Named("Cancel"));
        Assert.IsNull(Sent("models.delete"));

        Page("NavLive");
        Pattern<ExpandCollapsePattern>(Get("TableBox"), ExpandCollapsePattern.Pattern).Collapse();
        Wait("the fold", () => !AppSettings.Load(SettingsFile).LiveOpen);
    }

    [TestMethod]
    public void AnEmptyOutputFolderSaysSo()
    {
        Launch();
        Page("NavReview");
        Named("Nothing to see here!");
        Press("ToScanButton");
        Wait("the Scan page", () => Look("StartButton") is not null);
    }
}
