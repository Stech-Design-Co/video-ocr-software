using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Automation;
using Microsoft.VisualStudio.TestTools.UnitTesting;
using VideoOCR.Core;

namespace VideoOCR.Tests;

/// <summary>The window's side of the changes agreed in the hands-on review.</summary>
public partial class WindowTests
{
    delegate bool EachWindow(nint window, nint data);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(nint parent, EachWindow each, nint data);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassNameW(nint window, StringBuilder name, int length);

    const int Enter = 0x0D, Escape = 0x1B, Left = 0x25, Up = 0x26, Down = 0x28;

    /// <summary>A key sent to this window alone: the user's keyboard is not touched.</summary>
    void Key(int key)
    {
        nint input = 0;
        EnumChildWindows(_window.Current.NativeWindowHandle, (w, _) =>
        {
            var name = new StringBuilder(200);
            GetClassNameW(w, name, name.Capacity);
            if (name.ToString().Contains("InputSite")) input = w;
            return true;
        }, 0);
        Assert.AreNotEqual((nint)0, input, "no input window");
        PostMessageW(input, 0x100, key, 1);
        PostMessageW(input, 0x101, key, unchecked((nint)0xC0000001));
        Thread.Sleep(200);
    }

    static string Focused() => AutomationElement.FocusedElement.Current.Name;

    void Focus(string name)
    {
        Named(name).SetFocus();
        Wait(name + " in focus", () => Focused() == name);
    }

    [TestMethod]
    public void TheVideoRowSaysHowManyAreSelected()
    {
        Launch();
        Assert.AreEqual("0 of 1 video selected", Text("PickRow"));
        Assert.IsFalse(On("PickRow"));
        Assert.IsNull(Look("Picked"), "closed at start");
        Fixture.Video(In, "a.mp4");
        Fixture.Video(In, "b.mp4");
        Press("RefreshButton");
        Wait("three videos", () => Text("PickRow") == "0 of 3 videos selected");
        Wait("all in the list", () => Videos().Count == 3);
        foreach (AutomationElement v in Videos().Cast<AutomationElement>().Where(v => v.Current.Name != "a.mp4"))
            Pattern<SelectionItemPattern>(v, SelectionItemPattern.Pattern).AddToSelection();
        Wait("two picked", () => Text("PickRow") == "2 of 3 videos selected");
        for (int i = 0; i < 2; i++) Press("RefreshButton"); // with the list open
        Thread.Sleep(500);
        Assert.AreEqual("2 of 3 videos selected", Text("PickRow"));
        Flip("PickRow");
        Wait("closed", () => Look("Picked") is null);
        Press("RefreshButton");
        Assert.AreEqual("2 of 3 videos selected", Text("PickRow"));
        foreach (var f in Directory.GetFiles(In)) File.Delete(f);
        Press("RefreshButton");
        Wait("no row without videos", () => Look("PickRow") is null);
    }

    [TestMethod]
    public void TheProgressRowCountsEachPassAndRemembersItsFold()
    {
        Launch();
        Assert.IsNull(Look("ProgressRow"), "nothing to show before a scan");
        SlowReads(0.6);
        Number("SamplesPerSecond", 2); // 10 frames
        PickTheVideo();
        Press("StartButton");
        Wait("the second opinion to load", () => Text("Status") == "Loading second opinion (glm-4.6v-flash)…", 30);
        Assert.AreEqual("10 of 10", Text("FirstDone"));
        Assert.AreEqual("50%", Text("Percent"));
        Assert.DoesNotContain("left", Text("Times"));
        Wait("time left", () => Text("Times").EndsWith("elapsed  ·  Less than a minute left"), 20);
        Assert.AreEqual("clip é.mp4 (1 of 1)", Text("ProgressRow"));
        Assert.AreEqual("10 of 10", Text("PickDone"));
        Wait("Done", () => Text("Status").StartsWith("Done in"), 30);
        Assert.AreEqual(("100%", "10 of 10", "10 of 10", "10 of 10"), (Text("Percent"), Text("PickDone"), Text("FirstDone"), Text("SecondDone")));
        Assert.DoesNotContain("left", Text("Times"));

        Flip("ProgressRow");
        Wait("the fold", () => !AppSettings.Load(SettingsFile).ProgressOpen);
        Assert.IsNull(Look("FirstDone"));
        Restart();
        Press("SettingsButton");
        Page("NavScan");
        Flip("Judge");
        PickTheVideo();
        Press("StartButton");
        Wait("Done", () => Text("Status").StartsWith("Done in"), 30);
        Assert.IsFalse(On("ProgressRow"));
        Flip("ProgressRow");
        Wait("open again", () => Text("FirstDone") == "4 of 4");
        Assert.IsNull(Look("SecondDone"), "no second opinion, no row");
        Assert.AreEqual("100%", Text("Percent"));
    }

    [TestMethod]
    public void AQueueSkipsWhatCannotBeReadAndSaysSo()
    {
        Launch();
        File.WriteAllText(Path.Combine(In, "broken.mp4"), "not a video");
        Fixture.CutVideo(Path.Combine(In, "cut.avi"));
        Press("RefreshButton");
        Wait("three videos", () => Videos().Count == 3);
        foreach (var name in new[] { "clip é.mp4", "broken.mp4", "cut.avi" })
            Pattern<SelectionItemPattern>(Videos().Cast<AutomationElement>().First(v => v.Current.Name == name), SelectionItemPattern.Pattern).AddToSelection();
        Type("FormatMask", "N.N"); // every reading gets flagged
        Press("StartButton");
        Wait("Done", () => Text("Status").StartsWith("Done in"), 40);
        Assert.EndsWith(". 1 of 3 videos could not be read.", Text("Status"));
        var problems = string.Join("\n", Texts(Get("Problems")));
        Assert.Contains("broken.mp4 could not be read: ", problems);
        Assert.Contains("cut.avi: Only ", problems);
        Assert.AreEqual("cut.avi (3 of 3)", Text("ProgressRow"));
        Assert.AreEqual(Text("ReadCount"), Text("FlagCount"), "the flags of the last video only");

        Page("NavScan");
        foreach (var f in Directory.GetFiles(In).Where(f => !f.EndsWith("broken.mp4"))) File.Delete(f);
        Press("RefreshButton");
        Wait("one video", () => Videos().Count == 1);
        Pattern<SelectionItemPattern>(Videos()[0], SelectionItemPattern.Pattern).Select();
        Press("StartButton");
        Wait("the error", () => Text("Status").StartsWith("ERROR - "));
        Assert.DoesNotContain("cut.avi", string.Join("\n", Texts(Get("Problems"))), "the last scan's lines are gone");
    }

    [TestMethod]
    public void ARefusedStartKeepsThePartialResults()
    {
        // the fake engine, with a GPU check that lasts
        const string host = "import sys, time, runpy; sys.path.insert(0, sys.argv[2]); import host, pipeline; "
            + "pipeline.check_gpu = lambda cfg: time.sleep(8) or 'ok checked'; runpy.run_path(sys.argv[1])";
        _engineCommand = $"{Fixture.Python}|-c|{host}|{Fixture.FakeHost}|{Path.Combine(Fixture.Repo, "modules")}";
        Launch();
        SlowReads(1);
        PickTheVideo();
        Press("StartButton");
        Wait("a reading", () => Text("ReadCount") is not ("" or "0"));
        Press("CancelButton");
        Wait("cancelled", () => Text("Status").StartsWith("Cancelled. Keep"));
        var read = Text("ReadCount");
        Press("SettingsButton");
        Press("GpuButton");
        Page("NavScan");
        Press("StartButton");
        Wait("refused", () => Text("Status").StartsWith("A scan or GPU check is running."));
        Assert.IsNotNull(Look("DiscardButton"));
        Assert.AreEqual(read, Text("ReadCount"));
        Assert.AreEqual("clip é.mp4 (1 of 1)", Text("ProgressRow"));
        Press("SaveButton");
        Wait("saved", () => Text("Note").StartsWith("Saved PARTIAL results"), 20);
    }

    [TestMethod]
    public void NothingFlaggedOffersAllReadings()
    {
        Launch();
        Flip("Judge");         // the made-up video goes past NN.N and its brightness jumps: without the checks on those, nothing is flagged
        Flip("TemporalCheck");
        Expand("More");
        Flip("FormatCheck");
        ScanToTheEnd();
        Assert.AreEqual("0", Text("FlagCount"));
        Press("ReviewButton");
        Named("Nothing was flagged in this run.");
        Assert.IsNull(Look("Table"));
        Assert.AreEqual("Show all 4 readings", Text("ShowAllButton"));
        Press("ShowAllButton");
        Wait("all rows", () => Rows().Count == 4);
        Assert.IsFalse(On("FlaggedOnly"));
        Assert.IsNull(Look("ShowAllButton"));
    }

    [TestMethod, DoNotParallelize] // it moves the keyboard focus
    public void UpAndDownMoveBetweenCorrections()
    {
        Launch();
        Fixture.MakeRun(Out, "run");
        OpenReview();
        Choose("SortBy", "Conf"); // as shown: 00:01, 00:04, ...
        Focus("Correction at 00:01");
        Key(Up);
        Assert.AreEqual("Correction at 00:01", Focused(), "nothing above the first row");
        Key(Down);
        Assert.AreEqual("Correction at 00:04", Focused());
        Key(Left);
        Assert.AreEqual("Correction at 00:04", Focused());
        Key(Up);
        Assert.AreEqual("Correction at 00:01", Focused());
        Key(Enter);
        Assert.AreEqual("Correction at 00:04", Focused());

        Correct("00:02", "9.6");
        Focus("Correction at 00:02");
        Key(Down);
        Key(Up);
        var selected = Pattern<TextPattern>(Named("Correction at 00:02"), TextPattern.Pattern).GetSelection();
        Assert.AreEqual("9.6", string.Concat(selected.Select(r => r.GetText(-1))), "all selected, so typing replaces it");
    }

    [TestMethod, DoNotParallelize] // it moves the keyboard focus
    public void APastedFolderOpensWithEnter()
    {
        Launch();
        Fixture.MakeRun(Out, "mine");
        var run = Fixture.MakeRun(Path.Combine(_tmp, "far é"), "elsewhere");
        var settings = File.ReadAllText(SettingsFile);
        OpenReview();
        Assert.AreEqual(Out, Value(Get("FolderPath")));
        Assert.IsNull(Look("BackToRunsButton"));

        void Put(string text)
        {
            Get("FolderPath").SetFocus();
            Wait("the box in focus", () => Focused() == "Results folder");
            Type("FolderPath", text);
        }
        Put("half typed");
        Key(Escape);
        Wait("put back", () => Value(Get("FolderPath")) == Out);
        Put("half typed");
        Get("SortBy").SetFocus();
        Wait("put back on leaving", () => Value(Get("FolderPath")) == Out);

        Put(In);
        Key(Enter);
        Wait("the problem", () => Text("FolderProblem").StartsWith("There are no results in in."));
        WaitPicked("mine");

        Put($" \"\\\\?\\{run}\" ");
        Key(Enter);
        WaitPicked("elsewhere");
        Assert.AreEqual(run, Value(Get("FolderPath")));
        Assert.IsNotNull(Look("BackToRunsButton"));
        Assert.IsNull(Look("FolderProblem"));

        Correct("00:00", "1.5");
        Put(Out + "\\");
        Key(Enter);
        Press(Named("Cancel")); // the corrections are asked about
        Wait("the question to go", () => _window.FindFirst(TreeScope.Descendants, new PropertyCondition(AutomationElement.NameProperty, "Don't save")) is null);
        WaitPicked("elsewhere");
        Assert.AreEqual(run, Value(Get("FolderPath")));
        Thread.Sleep(1000); // the app asks nothing new until the last question has finished fading
        Put(Out);
        Key(Enter);
        Press("SecondaryButton");
        WaitPicked("mine");
        Assert.AreEqual(Out, Value(Get("FolderPath")));
        Assert.IsNull(Look("BackToRunsButton"));
        Assert.AreEqual(settings, File.ReadAllText(SettingsFile));
    }
}
