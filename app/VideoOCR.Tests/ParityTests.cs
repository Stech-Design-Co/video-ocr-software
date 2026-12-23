using System.Diagnostics;
using System.Windows.Automation;
using Microsoft.VisualStudio.TestTools.UnitTesting;
using VideoOCR.Core;

namespace VideoOCR.Tests;

/// <summary>The lines of the v10 plan's checklist, one by one.</summary>
public partial class WindowTests
{
    string In => Path.Combine(_tmp, "in");
    string Out => Path.Combine(_tmp, "out");

    static List<string> Texts(AutomationElement e) =>
        [.. e.FindAll(TreeScope.Descendants, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Text)).Cast<AutomationElement>().Select(t => t.Current.Name)];

    /// <summary>The table's rows on screen, each as its texts joined with "|".</summary>
    List<string> Rows() => [.. Get("Table").FindAll(TreeScope.Children, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem))
        .Cast<AutomationElement>().Select(r => string.Join("|", Texts(r)))];

    void WaitRows(string what, params string[] want)
    {
        List<string> got = [];
        try { Wait(what, () => (got = Rows()).SequenceEqual(want)); }
        catch (TimeoutException) { Assert.Fail($"{what}:\n{string.Join("\n", got)}"); }
    }

    static string Value(AutomationElement e) => Pattern<ValuePattern>(e, ValuePattern.Pattern).Current.Value;
    string Correction(string at) => Value(Named($"Correction at {at}"));
    void Correct(string at, string text) => Pattern<ValuePattern>(Named($"Correction at {at}"), ValuePattern.Pattern).SetValue(text);
    bool On(string id) => Pattern<TogglePattern>(Get(id), TogglePattern.Pattern).Current.ToggleState == ToggleState.On;

    void WaitPicked(string run)
    {
        string? got = null;
        try { Wait(run, () => (got = Pattern<SelectionPattern>(Get("RunPick"), SelectionPattern.Pattern).Current.GetSelection().FirstOrDefault()?.Current.Name) == run); }
        catch (TimeoutException) { Assert.Fail($"The run shown is '{got}', not '{run}'"); }
    }

    void Restart()
    {
        Pattern<WindowPattern>(_window, WindowPattern.Pattern).Close();
        Assert.IsTrue(_app.WaitForExit(10_000));
        Start();
    }

    void OpenReview(bool all = true)
    {
        Page("NavReview");
        Wait("the run", () => Text("CountText") != "");
        if (all) Flip("FlaggedOnly");
    }

    [TestMethod, DoNotParallelize] // it moves the keyboard focus
    public void HealthAndModelNamesFollowTheChoices()
    {
        Launch();
        var models = Path.Combine(_tmp, "models");
        Wait("two missing", () => Text("HealthText").Contains("qwen3.5-9b is not downloaded (Settings > Models).") && Text("HealthText").Contains("glm-4.6v-flash is not"));
        Assert.AreEqual("Reader: qwen3.5-9b\nJudge: glm-4.6v-flash", Text("WhoText").ReplaceLineEndings("\n"));
        Expand("More");
        Choose("LocalReader", "qwen3-vl-8b");
        Wait("the new reader", () => Text("HealthText").Contains("qwen3-vl-8b is not") && !Text("HealthText").Contains("qwen3.5"));
        Assert.StartsWith("Reader: qwen3-vl-8b", Text("WhoText"));

        Fixture.Run(Fixture.Python, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import models\nfor n in models.LOCAL_MODELS:\n  for p in models.model_files(sys.argv[2], n): p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b'x')",
            Path.Combine(Fixture.Repo, "modules"), models);
        Press("SettingsButton");
        Press("RefreshButton");
        Wait("ready", () => Text("HealthText") == "Ready");
        Assert.Contains("installed", Texts(_window));
        Choose("ModelPick", "qwen3-vl-8b");
        Press("RemoveButton");
        Press("PrimaryButton"); // of the question
        Wait("removed", () => Text("ModelNote") == "qwen3-vl-8b removed.");
        Wait("health again", () => Text("HealthText") == "qwen3-vl-8b is not downloaded (Settings > Models).");

        Get("ModelsDir").SetFocus();
        Type("ModelsDir", Path.Combine(_tmp, "gone"));
        Get("InputDir").SetFocus();
        Wait("both named", () => Text("HealthText").Contains("glm-4.6v-flash is not"));
        Assert.Contains("Model storage folder not found", Text("FolderNote"));
        Type("InputDir", Path.Combine(_tmp, "nowhere"));
        Get("OutputsDir").SetFocus();
        Wait("the input folder's note", () => Text("FolderNote").Contains("Input folder not found: check the path."));

        Assert.IsNull(Look("BaseUrl"));
        Flip("Remote");
        Wait("the remote names", () => Text("WhoText").ReplaceLineEndings("\n") == "Reader: qwen/qwen3-vl-4b\nJudge: minicpm-v-4_5");
        foreach (var id in new[] { "BaseUrl", "RemoteReader", "RemoteJudge", "ApiKey", "JudgeSwap" }) Get(id);
        Assert.IsTrue(Get("ApiKey").Current.IsPassword);
        Get("RemoteReader").SetFocus();
        Type("RemoteReader", "other/reader");
        Get("RemoteJudge").SetFocus();
        Wait("the new name", () => Text("WhoText").StartsWith("Reader: other/reader"));
        Flip("Remote");
        Wait("the local names", () => Text("WhoText").StartsWith("Reader: qwen3-vl-8b"));

        Press("GpuButton");
        Wait("the answer", () => Texts(_window).Any(t => t.StartsWith("nvidia-smi unavailable")));
        Press("BackButton");
        Wait("the Scan page", () => Look("StartButton") is not null);
    }

    [TestMethod]
    public void VideosGoInTheOrderTheyWerePickedAndTheListKeepsUp()
    {
        Launch();
        Fixture.Video(In, "a.mp4");
        File.WriteAllText(Path.Combine(In, "notes.txt"), "");
        Page("NavLive");
        Page("NavScan");
        Wait("the new video", () => Videos().Count == 2);
        AutomationElement Item(string name) => Videos().Cast<AutomationElement>().First(v => v.Current.Name == name);
        Pattern<SelectionItemPattern>(Item("clip é.mp4"), SelectionItemPattern.Pattern).AddToSelection();
        Pattern<SelectionItemPattern>(Item("a.mp4"), SelectionItemPattern.Pattern).AddToSelection();
        Fixture.Video(In, "b.mp4");
        Press("RefreshButton");
        Wait("three videos", () => Videos().Count == 3);
        Press("StartButton");
        var sent = Wait("scan.start", () => Sent("scan.start"));
        Assert.AreEqual("clip é.mp4, a.mp4", string.Join(", ", sent["videos"]!.AsArray().Select(v => Path.GetFileName((string)v!))));
        Wait("Done", () => Text("Status").StartsWith("Done in"), 30);
        File.Delete(Path.Combine(In, "a.mp4"));
        Page("NavScan");
        Wait("two videos", () => Videos().Count == 2);
    }

    [TestMethod]
    public void ScanChoicesAreForgottenAndTheFoldIsRemembered()
    {
        Launch(new() { Theme = "light" });
        Type("FormatMask", "NNN");
        Flip("Judge");
        Flip("AllowNegative");
        Page("NavLive");
        Pattern<ExpandCollapsePattern>(Get("TableBox"), ExpandCollapsePattern.Pattern).Collapse();
        Wait("the fold", () => !AppSettings.Load(SettingsFile).LiveOpen);
        Restart();
        Assert.AreEqual("NN.N", Value(Get("FormatMask")));
        Assert.IsTrue(On("Judge"));
        Assert.IsFalse(On("AllowNegative"));
        Page("NavLive");
        Assert.AreEqual(ExpandCollapseState.Collapsed, Pattern<ExpandCollapsePattern>(Get("TableBox"), ExpandCollapsePattern.Pattern).Current.ExpandCollapseState);
        Press("SettingsButton");
        Assert.IsTrue(Pattern<SelectionItemPattern>(Named("Light"), SelectionItemPattern.Pattern).Current.IsSelected);
    }

    [TestMethod]
    public void TheLiveTableHasItsColumnsAndTheButtonsSayWhenThereIsNothing()
    {
        Launch();
        Page("NavLive");
        foreach (var id in new[] { "SheetButton", "FolderButton" })
        {
            Press(id);
            Wait("the note", () => Text("Note") == "Nothing to open yet. Scan a video first.");
        }
        Page("NavScan");
        Type("FormatMask", "N.N"); // every reading has more digits: all four get flagged
        ScanToTheEnd();
        var texts = Texts(Get("TableBox"));
        CollectionAssert.IsSubsetOf(new[] { "t", "Reading", "Conf", "Flags" }, texts);
        Wait("the flags", () => Rows().Count == 4 && Rows().All(r => r.Contains("format_fail")));
        Assert.MatchesRegex(@"^00:00\|\d+\.5\|0\.900\|.*format_fail", Rows()[0]); // the Live table keeps its own order
        Assert.AreEqual("4", Text("FlagCount"));
    }

    [TestMethod]
    public void CancelDropsTheWaitingVideosAndDiscardWritesNothing()
    {
        Launch();
        Fixture.Video(In, "next.mp4");
        Press("RefreshButton");
        Wait("both videos", () => Videos().Count == 2);
        foreach (AutomationElement v in Videos()) Pattern<SelectionItemPattern>(v, SelectionItemPattern.Pattern).AddToSelection();
        SlowReads(1.5);
        Press("StartButton");
        Wait("a reading", () => Text("ReadCount") is not ("" or "0"));
        Press("CancelButton");
        Wait("Cancelling", () => Text("CancelButton") == "Cancelling…" && !Enabled("CancelButton"));
        Wait("cancelled", () => Text("Status").StartsWith("Cancelled. Keep"), 5);
        Press("DiscardButton");
        Wait("discarded", () => Text("Note") == "Discarded. No spreadsheet written.");
        Assert.IsNull(Look("SaveButton"));
        Assert.HasCount(1, Directory.GetDirectories(Out));
        Assert.IsEmpty(Directory.GetFiles(Out, "*.xlsx", SearchOption.AllDirectories));
    }

    [TestMethod]
    public void APartialThatCannotBeSavedCanBeTriedAgain()
    {
        Launch();
        SlowReads(1);
        PickTheVideo();
        Press("StartButton");
        Wait("a reading", () => Text("ReadCount") is not ("" or "0"));
        Press("CancelButton");
        Wait("cancelled", () => Text("Status").StartsWith("Cancelled. Keep"));
        var run = Directory.GetDirectories(Out).Single();
        var inTheWay = Path.Combine(run, Path.GetFileName(run) + "_PARTIAL.xlsx");
        Directory.CreateDirectory(inTheWay);
        Press("SaveButton");
        Wait("the reason", () => Text("Note").Contains("PermissionError"));
        Directory.Delete(inTheWay);
        Press("SaveButton");
        Wait("saved", () => Text("Note").StartsWith("Saved PARTIAL results"));
        Assert.IsTrue(File.Exists(inTheWay));
    }

    static readonly string[] Five =
    [
        "00:00|0.990|24.0", "00:01|0.500|low_confidence|judge_disagree|23.5", "00:02|0.900|9.5", "00:03|N/A|format_fail|??", "00:04|0.700|missing|24.5",
    ];

    [TestMethod]
    public void ReviewShowsTheNewestRunAndItsRows()
    {
        Launch();
        Fixture.MakeRun(Out, "older", 200);
        Fixture.MakeRun(Out, "stopped", 100, partial: true);
        OpenReview(all: false);
        WaitPicked("stopped");
        Assert.IsTrue(On("FlaggedOnly"));
        WaitRows("flagged only", Five[1], Five[3]);
        Assert.AreEqual("2 of 5 readings", Text("CountText"));
        Assert.AreEqual("0 corrections (model readings are kept as read)", Text("CorrectionCount"));
        Flip("FlaggedOnly");
        WaitRows("all rows", Five);
        string[] columns = ["t", "Conf", "Flags", "Frame", "Model reading", "Correction"];
        var lefts = columns.Select(c => Named(c).Current.BoundingRectangle.Left).ToList();
        CollectionAssert.AreEqual(lefts.Order().ToList(), lefts, "the columns, left to right");
        Assert.IsNull(Look("ShowAllButton"));

        foreach (var (by, order) in new[] { ("Model reading", "21043"), ("Conf", "14203"), ("Flags", "13024") })
        {
            Choose("SortBy", by);
            WaitRows(by, [.. order.Select(i => Five[i - '0'])]);
        }
        Flip("Reverse");
        WaitRows("reversed", [.. "42031".Select(i => Five[i - '0'])]);
        Flip("Reverse");
        Choose("SortBy", "t");

        Fixture.MakeRun(Out, "newest");
        Press("RefreshButton");
        WaitPicked("newest");
        Choose("RunPick", "older");
        WaitPicked("older");
        Page("NavScan");
        Page("NavReview"); // looks again: the newest
        WaitPicked("newest");
    }

    [TestMethod]
    public void CorrectionsOnHiddenRowsAreKept()
    {
        Launch();
        var run = Fixture.MakeRun(Out, "run");
        OpenReview();
        Correct("00:00", "24.1");
        Correct("00:01", "23.6");
        Flip("FlaggedOnly");
        Wait("two rows", () => Rows().Count == 2);
        Assert.StartsWith("2 corrections", Text("CorrectionCount"));
        Press("SaveButton");
        Wait("saved", () => Text("Message") == "Saved 2 corrections to clip.xlsx");
        var sent = Sent("runs.save_corrections")!["corrections"]!;
        Assert.AreEqual(("24.1", "23.6"), ((string)sent["t0000.png"]!, (string)sent["t0001.png"]!));
        Flip("FlaggedOnly");
        Wait("five rows", () => Rows().Count == 5);
        Assert.AreEqual("24.1", Correction("00:00"));
        Assert.IsTrue(Directory.Exists(run));
    }

    [TestMethod]
    public void ACorrectionTypedWhileTheRunLoadsAgainIsKept()
    {
        _loadTime = "2";
        Launch();
        Fixture.MakeRun(Out, "run");
        OpenReview();
        Page("NavScan");
        Page("NavReview");
        Correct("00:01", "9.5"); // the rows from before are still on screen
        Thread.Sleep(3500);
        Assert.AreEqual("9.5", Correction("00:01"));
        Press("SaveButton");
        Wait("saved", () => Text("Message").StartsWith("Saved 1 corrections"));
    }

    [TestMethod]
    public void ASheetOpenInExcelIsSaidAndNothingIsLost()
    {
        Launch();
        var sheet = Path.Combine(Fixture.MakeRun(Out, "run"), "clip.xlsx");
        OpenReview();
        Correct("00:02", "9.6");
        using (new FileStream(sheet, FileMode.Open, FileAccess.ReadWrite, FileShare.Read)) // as Excel holds it
        {
            Press("SaveButton");
            Wait("the reason", () => Text("Message").StartsWith("Could not save") && Text("Message").Contains("Close it if it is open in Excel"));
            Assert.IsFalse(Get("Message").Current.IsOffscreen);
        }
        Assert.AreEqual("9.6", Correction("00:02"));
        Press("SaveButton");
        Wait("saved", () => Text("Message").StartsWith("Saved 1 corrections"));
    }

    [TestMethod]
    public void AFrameIsEnlargedBesideTheTable()
    {
        Launch();
        Fixture.MakeRun(Out, "run");
        OpenReview();
        Press(Named("Enlarge the frame at 00:01"));
        Wait("its text", () => Text("PreviewText") == "00:01  ·  read 23.5");
        var table = Get("Table").Current.BoundingRectangle;
        Wait("the picture", () => Look("Preview") is { } p && p.Current.BoundingRectangle.Width > 100);
        Assert.IsGreaterThanOrEqualTo(table.Right, Get("Preview").Current.BoundingRectangle.Left, "outside the part that scrolls");
        Press(Named("Enlarge the frame at 00:04"));
        Wait("the reason", () => Text("PreviewText").StartsWith("00:04: the frame can't be opened"));
        Assert.DoesNotContain(@"\\?\", Text("PreviewText"));
    }

    [TestMethod]
    public void ClosingDuringADownloadAsksFirst()
    {
        _downloadStep = "3";
        Launch();
        Press("SettingsButton");
        Press("DownloadButton");
        Wait("progress", () => Text("ModelNote").Contains("of 10.0 GB"));
        Pattern<WindowPattern>(_window, WindowPattern.Pattern).Close();
        Press(Named("Keep downloading"));
        Wait("the question to go", () => _window.FindFirst(TreeScope.Descendants, new PropertyCondition(AutomationElement.NameProperty, "Keep downloading")) is null);
        Thread.Sleep(300);
        Assert.IsFalse(_app.HasExited);
        Assert.IsFalse(Enabled("RemoveButton"));
        Press(Wait("the question again", () => // closing is ignored while the first question fades
        {
            Pattern<WindowPattern>(_window, WindowPattern.Pattern).Close();
            Thread.Sleep(300);
            return _window.FindFirst(TreeScope.Descendants, new PropertyCondition(AutomationElement.NameProperty, "Stop and close"));
        }));
        Assert.IsTrue(_app.WaitForExit(10_000));
    }

    [TestMethod]
    public void AnOutputFolderThatCannotBeWrittenIsSaid()
    {
        Launch();
        File.WriteAllText(Out, "a file where the folder should be");
        PickTheVideo();
        Press("StartButton");
        Wait("the reason", () => Text("Status").Contains("Can't write to the output folder") && Text("Status").Contains("Choose another one under Settings"));
        Page("NavScan");
        Wait("Start to be on", () => Enabled("StartButton"));
    }

    [TestMethod]
    public void AStartThatFailsPointsToTheLog()
    {
        _tmp = Fixture.NewFolder();
        var broken = Path.Combine(_tmp, "app"); // the app without the index of its pages
        Fixture.Run("cmd", "/c", "robocopy", AppFolder, broken, "/E", "/XF", "VideoOCR-Steady-tryout.pri", "/MT:8", "/NFL", "/NDL");
        _app = Process.Start(new ProcessStartInfo(Path.Combine(broken, "VideoOCR-Steady-tryout.exe")) { UseShellExecute = false, Environment = { ["VIDEOOCR_HOME"] = _tmp } })!;
        var box = Wait("the message", () => AutomationElement.RootElement.FindFirst(TreeScope.Children, new AndCondition(
            new PropertyCondition(AutomationElement.ProcessIdProperty, _app.Id), new PropertyCondition(AutomationElement.ClassNameProperty, "#32770"))));
        var text = string.Join(" ", Texts(box));
        Assert.Contains("Video OCR has to close", text);
        Assert.Contains(Path.Combine(_tmp, "app.log"), text);
        Press(Named("OK", box));
        Assert.IsTrue(_app.WaitForExit(5000));
        Assert.IsTrue(File.Exists(Path.Combine(_tmp, "app.log")));
    }
}
