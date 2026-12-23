using System.Diagnostics;
using System.Text.Json.Nodes;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.Windows.Storage.Pickers;
using VideoOCR.Core;

namespace VideoOCR;

public sealed partial class MainWindow : Window
{
    public static readonly string AppFolder = AppContext.BaseDirectory;
    static readonly string SettingsFile = Path.Combine(App.Home ?? AppFolder, "ui_settings.json");
    static readonly string EngineLog = Path.Combine(App.LogFolder, "engine.log");

    EngineClient? _engine;
    bool _closing, _dialogOpen;
    int _healthRun;

    public AppSettings Saved { get; } = AppSettings.Load(SettingsFile);
    public string InputDir => Saved.InputDir == "" ? "" : AppSettings.FullPath(AppFolder, Saved.InputDir);
    public string OutputsDir => AppSettings.FullPath(AppFolder, Saved.OutputsDir);
    public string ModelsDir => AppSettings.FullPath(AppFolder, Saved.ModelsDir);

    /// <summary>The engine has answered hello.</summary>
    public bool EngineReady { get; private set; }

    public MainWindow()
    {
        InitializeComponent();
        VersionText.Text = $"v{typeof(MainWindow).Assembly.GetName().Version!.ToString(3)}";
        ApplyTheme();
        AppWindow.Closing += Closing;
        Settings.ShowSaved(Saved);
        Live.ShowSaved(Saved);

        Root.Loaded += async (_, _) =>
        {
            double scale = Root.XamlRoot.RasterizationScale;
            var screen = DisplayArea.GetFromWindowId(AppWindow.Id, DisplayAreaFallback.Nearest).WorkArea;
            var (width, height) = (Math.Min((int)(1280 * scale), screen.Width), Math.Min((int)(880 * scale), screen.Height));
            AppWindow.MoveAndResize(new(screen.X + (screen.Width - width) / 2, screen.Y + (screen.Height - height) / 2, width, height));
            Nav.SelectedItem = NavScan;
            FormChanged();
            await StartEngineAsync();
        };
    }

    /// <summary>Null, or why the settings could not be saved: a read-only folder must not end the app.</summary>
    public string? SaveSettings()
    {
        try
        {
            Saved.Save(SettingsFile);
            return null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            return $"Could not save the settings: {e.Message}";
        }
    }

    public void ApplyTheme()
    {
        Root.RequestedTheme = Saved.Theme == "light" ? ElementTheme.Light : ElementTheme.Dark;
        AppWindow.TitleBar.PreferredTheme = Saved.Theme == "light" ? TitleBarTheme.Light : TitleBarTheme.Dark;
    }

    public void BringForward()
    {
        if (AppWindow.Presenter is OverlappedPresenter { State: OverlappedPresenterState.Minimized } p) p.Restore();
        Activate();
    }

    // --- pages ---
    void NavChanged(NavigationView sender, NavigationViewSelectionChangedEventArgs e)
    {
        if (e.SelectedItem is NavigationViewItem { Tag: string page }) ShowPage(page);
    }

    public async void ShowPage(string page)
    {
        var item = page switch { "scan" => NavScan, "live" => NavLive, "review" => NavReview, _ => null };
        if (item is not null && !item.Equals(Nav.SelectedItem))
        {
            Nav.SelectedItem = item; // comes back here through NavChanged; going on as well would open the page twice
            return;
        }
        Nav.SelectedItem = item;
        foreach (var (name, view) in new (string, UIElement)[] { ("scan", Scan), ("live", Live), ("review", Review), ("settings", Settings) })
            view.Visibility = name == page ? Visibility.Visible : Visibility.Collapsed;
        if (page == "scan") Scan.RefreshVideos();
        if (page == "review") await Review.OpenAsync();
    }

    void SettingsClicked(object sender, RoutedEventArgs e) => ShowPage("settings");

    // --- engine ---
    static (string Exe, string[] Args) EngineCommand()
    {
        // VIDEOOCR_ENGINE runs another engine, for development and tests: "python.exe|modules\host.py"
        if (Environment.GetEnvironmentVariable("VIDEOOCR_ENGINE") is { Length: > 0 } other)
            return (other.Split('|')[0], other.Split('|')[1..]);
        return (Path.Combine(AppFolder, "engine", "VideoOCR.Engine.exe"), []);
    }

    async Task StartEngineAsync()
    {
        EngineBar.IsOpen = false;
        try
        {
            var (exe, args) = EngineCommand();
            var engine = _engine = new EngineClient(exe, args, EngineLog);
            engine.Event += m => DispatcherQueue.TryEnqueue(() => { if (engine == _engine) OnEngineEvent(m); });
            engine.Died += () => DispatcherQueue.TryEnqueue(() => { if (engine == _engine) EngineGone("The engine stopped"); });
            engine.Listen();
            var hello = engine.AskAsync("hello", new() { ["protocol"] = EngineClient.Protocol });
            if (await Task.WhenAny(hello, Task.Delay(30_000)) != hello)
            {
                if (engine == _engine) EngineGone("The engine did not answer");
                return;
            }
            await hello;
            EngineReady = true;
            Scan.ShowState();
            Settings.ShowState();
            if (Review.Visibility == Visibility.Visible) await Review.OpenAsync();
            await RefreshHealthAsync();
        }
        catch (Exception e) when (e is EngineException or System.ComponentModel.Win32Exception or IOException or UnauthorizedAccessException)
        {
            if (!EngineBar.IsOpen) EngineGone("The engine can't start", e.Message); // else it is already explained
        }
    }

    void EngineGone(string title, string? why = null)
    {
        if (_closing) return;
        why = string.Join(Environment.NewLine, new[] { why, _engine?.LogTail }.Where(s => !string.IsNullOrEmpty(s)));
        var engine = _engine;
        _engine = null;
        engine?.Dispose();
        EngineReady = false;
        EngineBar.Title = title;
        EngineBar.Message = why + (why == "" ? "" : Environment.NewLine)
            + "Readings already made are kept: scanning the same video again carries on from them.";
        EngineBar.IsOpen = true;
        HealthText.Text = "The engine is not running";
        HealthText.Style = (Style)Application.Current.Resources["Problem"];
        Live.EngineGone();
        Settings.EngineGone();
        Scan.ShowState();
    }

    async void RestartClicked(object sender, RoutedEventArgs e) => await StartEngineAsync();

    void OpenLogClicked(object sender, RoutedEventArgs e) => OpenInWindows(EngineLog);

    /// <summary>Ends the engine at once and starts a new one: for a cancel that can't get through a model load.</summary>
    public async Task ForceStopAsync()
    {
        var engine = _engine;
        _engine = null;
        EngineReady = false;
        engine?.Dispose();
        Live.EngineGone();
        Settings.EngineGone();
        await StartEngineAsync();
    }

    public Task<JsonObject> AskAsync(string command, JsonObject? fields = null) =>
        _engine?.AskAsync(command, fields) ?? Task.FromException<JsonObject>(new EngineException("The engine is not running."));

    void OnEngineEvent(JsonObject m)
    {
        var name = (string)m["event"]!;
        if (name == "models.progress") Settings.OnProgress(m);
        else Live.OnEvent(name, m);
    }

    /// <summary>The model choice changed: the sidebar follows, and the checks run again.</summary>
    public async void FormChanged()
    {
        var form = CurrentForm();
        WhoText.Text = $"Reader: {form.Reader}\nJudge: {form.SecondOpinion}";
        await RefreshHealthAsync();
    }

    public async Task RefreshHealthAsync()
    {
        if (!EngineReady) return;
        int run = ++_healthRun;
        HealthText.Text = "Checking…";
        HealthText.Style = (Style)Application.Current.Resources["Quiet"];
        try
        {
            var form = CurrentForm();
            var r = await AskAsync("health", new() { ["models_dir"] = ModelsDir, ["reader"] = form.LocalReader, ["judge"] = form.LocalJudge });
            if (run != _healthRun) return; // a newer check is on its way
            GpuText.Text = $"GPU: {(string?)r["gpu"] ?? "none found"}";
            var problems = r["problems"]!.AsArray().Select(p => (string)p!).ToList();
            HealthText.Text = problems.Count == 0 ? "Ready" : string.Join("\n", problems);
            if (problems.Count > 0) HealthText.Style = (Style)Application.Current.Resources["Problem"];
        }
        catch (EngineException e)
        {
            if (run == _healthRun) HealthText.Text = e.Message;
        }
    }

    /// <summary>Every setting of a scan, from the Scan and Settings pages.</summary>
    public ScanForm CurrentForm() => Settings.Fill(Scan.Form()) with { OutputsDir = OutputsDir, ModelsDir = ModelsDir };

    // --- small services for the pages ---
    /// <summary>None means the user closed the question, or another one is open.</summary>
    public async Task<ContentDialogResult> AskUserAsync(string title, string text, string yes, string? no = null, string cancel = "Cancel")
    {
        if (_dialogOpen) return ContentDialogResult.None;
        _dialogOpen = true;
        try
        {
            var box = new ContentDialog
            {
                XamlRoot = Root.XamlRoot, RequestedTheme = Root.RequestedTheme, Title = title, Content = text,
                PrimaryButtonText = yes, SecondaryButtonText = no ?? "", CloseButtonText = cancel, DefaultButton = ContentDialogButton.Close,
            };
            return await box.ShowAsync();
        }
        finally
        {
            _dialogOpen = false;
        }
    }

    /// <summary>The Windows folder picker, starting in `start` if it exists. Null when the user cancels.</summary>
    public async Task<string?> PickFolderAsync(string start)
    {
        var picker = new FolderPicker(AppWindow.Id);
        if (Directory.Exists(start)) picker.SuggestedFolder = start;
        return (await picker.PickSingleFolderAsync())?.Path;
    }

    public static void OpenInWindows(string path)
    {
        try { Process.Start(new ProcessStartInfo(path) { UseShellExecute = true })?.Dispose(); }
        catch (Exception e) when (e is System.ComponentModel.Win32Exception or FileNotFoundException) { }
    }

    // --- closing ---
    async void Closing(AppWindow sender, AppWindowClosingEventArgs e)
    {
        if (_closing) return;
        e.Cancel = true;
        if (Live.Scanning && await AskUserAsync("A scan is running", "Closing stops it. Readings already made are kept, so scanning the same video again carries on from them.",
                                                "Stop and close", cancel: "Keep scanning") != ContentDialogResult.Primary) return;
        if (Settings.Downloading && await AskUserAsync("A model is downloading", "Closing stops it. It carries on where it stopped the next time you download it.",
                                                       "Stop and close", cancel: "Keep downloading") != ContentDialogResult.Primary) return;
        if (!await Review.MayLeaveAsync())
        {
            ShowPage("review"); // where the corrections are, and why they could not be saved
            return;
        }
        _closing = true;
        AppWindow.Hide();
        if (_engine is not null) await _engine.ShutdownAsync();
        Close();
    }
}
