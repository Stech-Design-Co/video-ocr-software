using System.Windows.Automation;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace VideoOCR.Tests;

/// <summary>Review's "Open a results folder…": a run from anywhere, without changing Settings.</summary>
public partial class WindowTests
{
    void OpenFolder(string path)
    {
        Press("OpenFolderButton");
        Accept(Dialog(), "1152", path);
    }

    /// <summary>Everything in the folder with its time, read fresh: a listing can give times that are a little old.</summary>
    static string[] Contents(string folder) =>
        [.. new DirectoryInfo(folder).EnumerateFileSystemInfos("*", SearchOption.AllDirectories).Select(f => { f.Refresh(); return $"{f.FullName} {f.LastWriteTimeUtc.Ticks}"; }).Order()];

    [TestMethod]
    public void ARunFromAnywhere()
    {
        Launch();
        var settings = File.ReadAllText(SettingsFile);
        var run = Fixture.MakeRun(Path.Combine(_tmp, "far é° [1] #%"), "moved run", partial: true);
        var before = Contents(run);
        Page("NavReview");
        Named("Nothing to see here!"); // the button works without any run in the output folder
        Assert.IsNull(Look("BackToRunsButton"));
        OpenFolder(run);
        Wait("which folder", () => Value(Get("FolderPath")) == run);
        WaitPicked("moved run");
        Assert.AreEqual("1 of 5 frames are missing from this folder.", Text("Message"));
        Flip("FlaggedOnly");
        WaitRows("its rows", Five);
        Press(Named("Enlarge the frame at 00:01"));
        Wait("the picture", () => Text("PreviewText") == "00:01  ·  read 23.5");
        CollectionAssert.AreEqual(before, Contents(run), "opening it changes nothing in it");

        Correct("00:03", "24.2");
        Press("SaveButton");
        Wait("saved", () => Text("Message") == "Saved 1 corrections to moved run_PARTIAL.xlsx");
        Assert.HasCount(before.Length, Contents(run), "no other file was left there");
        Assert.IsFalse(Directory.Exists(Out));

        Press("RefreshButton");
        Page("NavScan");
        Page("NavReview");
        Wait("still that folder", () => Value(Get("FolderPath")) == run && Correction("00:03") == "24.2");
        Press("BackToRunsButton");
        Named("Nothing to see here!");
        Assert.AreEqual(Out, Value(Get("FolderPath")));
        Assert.IsNull(Look("BackToRunsButton"));
        OpenFolder(run);
        WaitPicked("moved run");
        Restart();
        Page("NavReview");
        Named("Nothing to see here!");
        Assert.AreEqual(settings, File.ReadAllText(SettingsFile));
    }

    [TestMethod]
    public void AFolderOfRunsAndUnsavedCorrections()
    {
        Launch();
        Fixture.MakeRun(Out, "mine");
        var many = Path.Combine(_tmp, "many");
        Fixture.MakeRun(many, "first", 100);
        Fixture.MakeRun(many, "second");
        OpenReview();
        WaitPicked("mine");
        OpenFolder(many);
        WaitPicked("second");
        Choose("RunPick", "first");
        WaitPicked("first");
        Press("RefreshButton");
        WaitPicked("first");

        Correct("00:00", "1.5");
        Press("BackToRunsButton");
        Press(Named("Cancel"));
        WaitPicked("first");
        Assert.AreEqual("1.5", Correction("00:00"));
        OpenFolder(many);
        Press("SecondaryButton"); // Don't save
        WaitPicked("second");
        Correct("00:00", "2.5");
        Press("BackToRunsButton");
        Press("PrimaryButton"); // Save
        WaitPicked("mine");
        StringAssert.EndsWith((string)Sent("runs.save_corrections")!["run"]!, @"many\second");

        OpenFolder(many);
        WaitPicked("second");
        Page("NavScan");
        ScanToTheEnd();
        Press("ReviewButton"); // the scan just made, not the folder
        Wait("the new run", () => Text("CountText").EndsWith("of 4 readings"));
        Assert.IsNull(Look("BackToRunsButton"));
    }

    [TestMethod]
    public void ReviewAfterAScanNamesTheRun()
    {
        Launch();
        ScanToTheEnd();
        Press("ReviewButton");
        Wait("the new run", () => Text("CountText").EndsWith("of 4 readings"));
        Wait("the run's name in the box", () => ShowsItsChoice("RunPick"));
    }

    [TestMethod]
    public void OnlyTheRunAskedForLastIsShown()
    {
        _loadTime = "2";
        Launch();
        Fixture.MakeRun(Out, "older", 100);
        Fixture.MakeRun(Out, "mine");
        var run = Fixture.MakeRun(_tmp, "elsewhere");
        OpenReview();
        WaitPicked("mine");
        OpenFolder(run);
        Wait("it to be loading", () => ((string)Sent("runs.load")!["run"]!).EndsWith("elsewhere"));
        Choose("RunPick", "older");
        Thread.Sleep(5000);
        WaitPicked("older");
        Assert.IsNull(Look("BackToRunsButton"));
        Correct("00:01", "9.5");
        Press("SaveButton");
        Wait("saved", () => Text("Message").StartsWith("Saved 1 corrections"));
        StringAssert.EndsWith((string)Sent("runs.save_corrections")!["run"]!, "older");
    }

    [TestMethod]
    public void AFolderThatCannotBeOpenedOrSavedIsSaid()
    {
        Launch();
        Fixture.MakeRun(Out, "mine");
        var usb = Path.Combine(_tmp, "usb");
        var run = Fixture.MakeRun(usb, "run");
        var bare = Fixture.MakeRun(_tmp, "bare");
        File.Delete(Path.Combine(bare, "clip.xlsx"));
        OpenReview();
        foreach (var (folder, says) in new[] { (In, "There are no results in in."), (bare, "The spreadsheet is missing from bare.") })
        {
            OpenFolder(folder);
            Wait(says, () => Text("FolderProblem").StartsWith(says));
            WaitPicked("mine"); // the page stays as it was
        }
        OpenFolder(run);
        WaitPicked("run");
        Assert.IsNull(Look("FolderProblem"));
        Correct("00:02", "9.6");
        var sheet = Path.Combine(run, "clip.xlsx");
        File.SetAttributes(sheet, FileAttributes.ReadOnly);
        Press("SaveButton");
        Wait("read-only", () => Text("Message").Contains("the file or its folder is read-only"));
        File.SetAttributes(sheet, FileAttributes.Normal);

        Directory.Move(usb, usb + "-unplugged");
        Press("SaveButton");
        Wait("unplugged", () => Text("Message").Contains("connect it again"));
        Page("NavScan");
        Page("NavReview");
        Wait("unplugged, on opening", () => Text("Message").Contains("connect it again"));
        Assert.AreEqual("9.6", Correction("00:02"));
        Directory.Move(usb + "-unplugged", usb);
        Press("SaveButton");
        Wait("saved", () => Text("Message").StartsWith("Saved 1 corrections"));
        Directory.Delete(Path.Combine(run, "all_frames"), true);
        Press("RefreshButton");
        Wait("no frames", () => Text("Message") == "5 of 5 frames are missing from this folder.");
    }
}
