using System.Runtime.InteropServices;
using System.Windows.Automation;
using Microsoft.VisualStudio.TestTools.UnitTesting;
using VideoOCR.Core;

namespace VideoOCR.Tests;

/// <summary>The Browse buttons, with the real Windows picker.</summary>
public partial class WindowTests
{
    [DllImport("user32.dll")] static extern bool PostMessageW(nint window, uint message, nint w, nint l);

    /// <summary>The Windows dialog the app has open.</summary>
    AutomationElement Dialog()
    {
        var its = new AndCondition(new PropertyCondition(AutomationElement.ProcessIdProperty, _app.Id), new PropertyCondition(AutomationElement.ClassNameProperty, "#32770"));
        return Wait("the picker", () => AutomationElement.RootElement.FindFirst(TreeScope.Children, its) ?? _window.FindFirst(TreeScope.Descendants, its));
    }

    static AutomationElement InDialog(AutomationElement dialog, string id, ControlType type) => Wait($"{id} in the picker", () => dialog.FindFirst(TreeScope.Descendants,
        new AndCondition(new PropertyCondition(AutomationElement.AutomationIdProperty, id), new PropertyCondition(AutomationElement.ControlTypeProperty, type))));

    static void CancelDialog(AutomationElement dialog) => Press(InDialog(dialog, "2", ControlType.Button));

    /// <summary>Types into the picker's name box and accepts. "1152" is that box in the folder picker, "1148" in the file picker.</summary>
    static void Accept(AutomationElement dialog, string box, string text)
    {
        Pattern<ValuePattern>(InDialog(dialog, box, ControlType.Edit), ValuePattern.Pattern).SetValue(text);
        var ok = Wait("the picker's button", () => dialog.FindFirst(TreeScope.Descendants,
            new AndCondition(new PropertyCondition(AutomationElement.AutomationIdProperty, "1"), new PropertyCondition(AutomationElement.ClassNameProperty, "Button"))));
        PostMessageW(ok.Current.NativeWindowHandle, 0xF5, 0, 0); // BM_CLICK: the file picker's Open button has no Invoke
    }

    /// <summary>Where the picker is: the text of its address bar.</summary>
    static string Place(AutomationElement dialog) => Wait("the address", () => dialog.FindAll(TreeScope.Descendants, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ToolBar))
        .Cast<AutomationElement>().Select(t => t.Current.Name).FirstOrDefault(n => n.Contains(":\\")));

    static void WaitPlace(AutomationElement dialog, string folder)
    {
        for (int i = 0; i < 25 && !Place(dialog).EndsWith(folder); i++) Thread.Sleep(200);
        Assert.EndsWith(folder, Place(dialog));
    }

    [TestMethod]
    [DataRow("InputDir", "Browse for the input folder", "in")]
    [DataRow("OutputsDir", "Browse for the output folder", "out")]
    [DataRow("ModelsDir", "Browse for the model storage folder", "models")]
    public void BrowsingForAFolder(string box, string button, string start)
    {
        Launch();
        Directory.CreateDirectory(Out);
        var odd = Directory.CreateDirectory(Path.Combine(_tmp, "odd é° [1] #% & co")).FullName;
        string Saved() { var s = AppSettings.Load(SettingsFile); return box switch { "InputDir" => s.InputDir, "OutputsDir" => s.OutputsDir, _ => s.ModelsDir }; }
        var before = File.ReadAllText(SettingsFile);
        Press("SettingsButton");

        Press(Named(button));
        var dialog = Dialog();
        WaitPlace(dialog, Path.Combine(_tmp, start));
        CancelDialog(dialog);
        Wait("the page", () => Enabled(box));
        Assert.AreEqual(Path.Combine(_tmp, start), Value(Get(box)));
        Assert.AreEqual(before, File.ReadAllText(SettingsFile));

        Press(Named(button));
        Accept(Dialog(), "1152", odd);
        Wait("the pick", () => Value(Get(box)) == odd);
        Wait("saved", () => Saved() == odd);
        Assert.StartsWith("Saved.", Text("FolderNote"));

        Directory.Delete(odd);
        Press(Named(button)); // the folder is gone: the picker still opens, somewhere else
        CancelDialog(Dialog());
        Assert.AreEqual(odd, Saved());
    }

    /// <summary>The videos in the drop box.</summary>
    List<string> Listed() => [.. Texts(_window).Where(t => Path.IsPathRooted(t) && VideoList.IsVideo(t))];

    [TestMethod]
    public void BrowsingForVideos()
    {
        Launch();
        Fixture.Video(In, "[2] a b.mp4");

        Press("BrowseButton");
        var dialog = Dialog();
        WaitPlace(dialog, In);
        CancelDialog(dialog);
        Thread.Sleep(300);
        Assert.IsEmpty(Listed());
        Assert.IsNull(Look("Problem"));

        Press("BrowseButton");
        Accept(Dialog(), "1148", "\"[2] a b.mp4\" \"clip é.mp4\"");
        Wait("both", () => Listed().Order().SequenceEqual(new[] { Path.Combine(In, "[2] a b.mp4"), Path.Combine(In, "clip é.mp4") }.Order()));
        foreach (AutomationElement v in Videos()) Pattern<SelectionItemPattern>(v, SelectionItemPattern.Pattern).AddToSelection(); // the same two again
        Press("StartButton");
        Wait("Done", () => Text("Status").StartsWith("Done in"), 40);
        Assert.HasCount(2, Sent("scan.start")!["videos"]!.AsArray());
        Assert.HasCount(2, Directory.GetDirectories(Out));

        Directory.Move(In, In + "-gone");
        Page("NavScan");
        Press("BrowseButton");
        CancelDialog(Dialog());
        Wait("the page", () => Enabled("StartButton"));
    }
}
