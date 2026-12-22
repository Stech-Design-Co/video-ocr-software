using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Windows.Automation;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace VideoOCR.Tests;

/// <summary>With the real mouse and keyboard, so only when asked for: set VIDEOOCR_HANDS=1 on an unlocked screen and keep off
/// the mouse for half a minute.</summary>
public partial class WindowTests
{
    [DllImport("user32.dll")] static extern nint SetThreadDpiAwarenessContext(nint context);
    [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] static extern void mouse_event(uint flags, int dx, int dy, uint data, nint extra);
    [DllImport("user32.dll")] static extern void keybd_event(byte key, byte scan, uint flags, nint extra);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern short VkKeyScanW(char c);
    [DllImport("user32.dll")] static extern nint GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(nint window);
    [DllImport("user32.dll")] static extern bool SetWindowPos(nint window, nint after, int x, int y, int width, int height, uint flags);

    static void NeedsHands()
    {
        if (Environment.GetEnvironmentVariable("VIDEOOCR_HANDS") != "1") Assert.Inconclusive("Set VIDEOOCR_HANDS=1 to let this test use the mouse and keyboard.");
        SetThreadDpiAwarenessContext(-4); // real pixels, as UI Automation gives them
    }

    /// <summary>Nothing is clicked or typed unless this window is in front.</summary>
    static void InFront(AutomationElement window)
    {
        nint handle = window.Current.NativeWindowHandle;
        Wait("the window in front", () =>
        {
            if (GetForegroundWindow() == handle) return true;
            SetForegroundWindow(handle);
            return false;
        }, 5);
    }

    static (int X, int Y) Middle(AutomationElement e)
    {
        var r = e.Current.BoundingRectangle;
        return ((int)(r.X + r.Width / 2), (int)(r.Y + r.Height / 2));
    }

    static void Click(AutomationElement e, int times = 1)
    {
        var (x, y) = Middle(e);
        SetCursorPos(x, y);
        Thread.Sleep(100);
        for (int i = 0; i < times; i++) // the 50 ms after: keys sent in the same instant as a click reach the box that had the focus before
        {
            mouse_event(2, 0, 0, 0, 0);
            mouse_event(4, 0, 0, 0, 0);
        }
        Thread.Sleep(50);
    }

    static void Key(byte key)
    {
        keybd_event(key, 0, 0, 0);
        keybd_event(key, 0, 2, 0);
    }

    void TypeKeys(string text)
    {
        InFront(_window);
        foreach (char c in text) Key((byte)VkKeyScanW(c));
        Thread.Sleep(200);
    }

    [TestMethod, DoNotParallelize]
    public void TypingInACorrection()
    {
        NeedsHands();
        Launch();
        Fixture.MakeRun(Out, "run");
        OpenReview();
        InFront(_window);
        Click(Named("Correction at 00:00"));
        TypeKeys("23.2"); // at once: the first key must not get lost
        Assert.AreEqual("23.2", Correction("00:00"));
        Key(13);
        TypeKeys("7.5");
        Assert.AreEqual("7.5", Correction("00:01"), "Enter goes to the next row");
        Click(Named("Correction at 00:00"));
        TypeKeys("19");
        Assert.AreEqual("19", Correction("00:00"), "typing replaces what is there");
        Click(Named("Correction at 00:02"));
        Click(Named("Correction at 00:00"), times: 2);
        Thread.Sleep(200);
        TypeKeys(".5");
        Assert.AreEqual("19.5", Correction("00:00"), "a double-click edits it");
    }

    [TestMethod, DoNotParallelize]
    public void DraggingFromFileExplorer()
    {
        NeedsHands();
        Launch();
        var from = Directory.CreateDirectory(Path.Combine(_tmp, $"drag é° [1] {Environment.ProcessId}")).FullName;
        foreach (var name in new[] { "one.mp4", "two é°.mp4", "three [3].mp4" }) Fixture.Video(from, name);
        File.WriteAllText(Path.Combine(from, "notes.txt"), "");
        Directory.CreateDirectory(Path.Combine(from, "sub"));
        Process.Start("explorer.exe", $"\"{from}\"").Dispose();
        var explorer = Wait("File Explorer", () => AutomationElement.RootElement.FindAll(TreeScope.Children, new PropertyCondition(AutomationElement.ClassNameProperty, "CabinetWClass"))
            .Cast<AutomationElement>().FirstOrDefault(w => w.Current.Name.Contains(Path.GetFileName(from))));
        try
        {
            SetWindowPos(explorer.Current.NativeWindowHandle, 0, 0, 0, 900, 900, 0x40);
            SetWindowPos(_window.Current.NativeWindowHandle, 0, 920, 0, 1500, 1300, 0x40);
            AutomationElement Item(string name) => Wait(name, () => explorer.FindAll(TreeScope.Descendants, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.ListItem))
                .Cast<AutomationElement>().FirstOrDefault(i => i.Current.Name.StartsWith(name)));
            void Drag(params string[] names)
            {
                InFront(explorer);
                Pattern<SelectionItemPattern>(Item(names[0]), SelectionItemPattern.Pattern).Select();
                foreach (var n in names[1..]) Pattern<SelectionItemPattern>(Item(n), SelectionItemPattern.Pattern).AddToSelection();
                var name = Item(names[0]).FindFirst(TreeScope.Descendants, new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Edit)) ?? Item(names[0]);
                var r = name.Current.BoundingRectangle;
                var (x, y) = ((int)r.X + 20, (int)(r.Y + r.Height / 2));
                var (toX, toY) = Middle(Named("Drop one or more videos here"));
                SetCursorPos(x, y);
                Thread.Sleep(100);
                mouse_event(2, 0, 0, 0, 0);
                for (int i = 1; i <= 25; i++, Thread.Sleep(20)) SetCursorPos(x + (toX - x) * i / 25, y + (toY - y) * i / 25);
                Thread.Sleep(300);
                mouse_event(4, 0, 0, 0, 0);
            }
            List<string> Names() => [.. Listed().Select(p => Path.GetFileName(p)!)];

            Drag("one");
            Wait("one video", () => Names().SequenceEqual(["one.mp4"]));
            Drag("one", "two", "three", "notes", "sub");
            Wait("three videos", () => Names().Order().SequenceEqual(new[] { "one.mp4", "three [3].mp4", "two é°.mp4" }.Order()));
            Wait("what was refused", () => Text("Problem").StartsWith("Not added: ") && Text("Problem").Contains("notes.txt") && Text("Problem").Contains("sub"));
            Press("StartButton");
            Wait("Done", () => Text("Status").StartsWith("Done in"), 40);
            Assert.HasCount(3, Directory.GetDirectories(Out));
        }
        finally
        {
            mouse_event(4, 0, 0, 0, 0); // never leave the button down
            Pattern<WindowPattern>(explorer, WindowPattern.Pattern).Close();
        }
    }
}
