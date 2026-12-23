using System.Runtime.InteropServices;
using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;

namespace VideoOCR;

public partial class App : Application
{
    static Mutex? _only;  // held while the app runs
    static EventWaitHandle? _show;
    static int _failing;

    public static MainWindow Window { get; private set; } = null!;

    /// <summary>VIDEOOCR_HOME gives a test copy its own settings file, logs and "already running" check.</summary>
    public static readonly string? Home = Environment.GetEnvironmentVariable("VIDEOOCR_HOME");

    /// <summary>%LOCALAPPDATA%\VideoOCR-Steady-tryout: the try-out shares nothing with the released app.</summary>
    public static readonly string LogFolder =
        Home ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "VideoOCR-Steady-tryout");

    public App()
    {
        InitializeComponent();
        UnhandledException += (_, e) => Fail(e.Exception);
    }

    protected override void OnLaunched(LaunchActivatedEventArgs args)
    {
        SynchronizationContext.SetSynchronizationContext(new Guarded(DispatcherQueue.GetForCurrentThread()));
        var copy = Home?.Replace('\\', '/');
        _show = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\VideoOCR-Steady-tryout.Show" + copy);
        _only = new Mutex(true, @"Local\VideoOCR-Steady-tryout.Running" + copy, out bool first);
        if (!first) // already running: bring that window forward instead
        {
            _show.Set();
            Exit();
            return;
        }
        try
        {
            Window = new MainWindow();
            Window.Activate();
            ThreadPool.RegisterWaitForSingleObject(_show, (_, _) => Window.DispatcherQueue.TryEnqueue(Window.BringForward), null, -1, false);
        }
        catch (Exception e)
        {
            Fail(e);
        }
    }

    /// <summary>Where async handlers carry on. WinUI ends the app without a word if one of them throws, so it is caught here.</summary>
    sealed class Guarded(DispatcherQueue queue) : SynchronizationContext
    {
        public override void Post(SendOrPostCallback d, object? state) => queue.TryEnqueue(() =>
        {
            try { d(state); }
            catch (Exception e) { Fail(e); }
        });

        public override SynchronizationContext CreateCopy() => this;
    }

    static void Fail(Exception e)
    {
        if (Interlocked.Exchange(ref _failing, 1) == 1) return; // one message, for the first error
        var log = Path.Combine(LogFolder, "app.log");
        try
        {
            Directory.CreateDirectory(LogFolder);
            File.AppendAllText(log, $"{DateTime.Now:s} {e}{Environment.NewLine}");
        }
        catch (IOException) { }
        MessageBoxW(0, $"Video OCR has to close: {e.Message}\n\nDetails are in {log}", "Video OCR - Steady try-out", 0x10);
        Environment.Exit(1);
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int MessageBoxW(nint owner, string text, string caption, uint type);
}
