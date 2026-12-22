using System.Text.Json.Nodes;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using VideoOCR.Core;

namespace VideoOCR;

public sealed record ModelRow(string Name, string State, string Size);

public sealed partial class SettingsPage : UserControl
{
    bool _filling, _checkingGpu;

    public bool Downloading { get; private set; }

    public SettingsPage()
    {
        InitializeComponent();
        var d = new ScanForm();
        BaseUrl.Text = d.BaseUrl;
        RemoteReader.Text = d.RemoteReader;
        RemoteJudge.Text = d.RemoteJudge;
        JudgeSwap.SelectedIndex = 0;
        ModelPick.ItemsSource = ScanPage.Models;
        ModelPick.SelectedItem = d.LocalReader;
    }

    MainWindow Main => App.Window;

    /// <summary>The page's part of a scan's settings.</summary>
    public ScanForm Fill(ScanForm form) => form with
    {
        Remote = Remote.IsChecked == true,
        BaseUrl = BaseUrl.Text.Trim(),
        RemoteReader = RemoteReader.Text.Trim(),
        RemoteJudge = RemoteJudge.Text.Trim(),
        ApiKey = ApiKey.Password.Trim(),
        JudgeSwapMode = JudgeSwap.SelectedIndex == 1 ? "manual" : "auto",
    };

    /// <summary>The saved settings into the boxes. The window passes itself: it isn't App.Window yet at start.</summary>
    public void ShowSaved(AppSettings saved)
    {
        _filling = true;
        InputDir.Text = saved.InputDir;
        OutputsDir.Text = saved.OutputsDir;
        ModelsDir.Text = saved.ModelsDir;
        Theme.SelectedIndex = saved.Theme == "light" ? 1 : 0;
        _filling = false;
    }

    public async void ShowState()
    {
        ShowButtons();
        await RefreshModelsAsync();
    }

    void ShowButtons()
    {
        bool idle = Main.EngineReady && !Downloading && !Main.Live.Scanning;
        RemoveButton.IsEnabled = idle;
        GpuButton.IsEnabled = Main.EngineReady && !Main.Live.Scanning && !_checkingGpu;
        DownloadButton.IsEnabled = Main.EngineReady && !Downloading;
    }

    /// <summary>A scan started or ended.</summary>
    public void ScanChanged() => ShowButtons();

    public void EngineGone()
    {
        if (Downloading) ModelNote.Text = "The download stopped with the engine. Download it again to carry on where it stopped.";
        Downloading = false;
        DownloadBar.Visibility = Visibility.Collapsed;
        ShowButtons();
    }

    // --- folders ---
    async void FolderLeft(object sender, RoutedEventArgs e) => await SaveFoldersAsync();

    async Task SaveFoldersAsync()
    {
        foreach (var box in new[] { InputDir, OutputsDir, ModelsDir }) box.Text = AppSettings.CleanFolder(box.Text);
        var s = Main.Saved;
        if ((s.InputDir, s.OutputsDir, s.ModelsDir) == (InputDir.Text, OutputsDir.Text, ModelsDir.Text)) return;
        (s.InputDir, s.OutputsDir, s.ModelsDir) = (InputDir.Text, OutputsDir.Text, ModelsDir.Text);
        FolderNote.Text = Main.SaveSettings() ?? "Saved.";
        if (s.InputDir != "" && !Directory.Exists(Main.InputDir)) FolderNote.Text += " Input folder not found: check the path.";
        if (!Directory.Exists(Main.ModelsDir)) FolderNote.Text += " Model storage folder not found: check the path, or download models below.";
        Main.Scan.RefreshVideos();
        await RefreshModelsAsync();
        await Main.RefreshHealthAsync();
    }

    async void BrowseClicked(object sender, RoutedEventArgs e)
    {
        var box = (TextBox)FindName((string)((FrameworkElement)sender).Tag);
        if (await Main.PickFolderAsync(AppSettings.FullPath(MainWindow.AppFolder, AppSettings.CleanFolder(box.Text))) is not { } chosen) return;
        box.Text = chosen;
        await SaveFoldersAsync();
    }

    // --- models ---
    void ShowModels(JsonObject reply) => ModelTable.ItemsSource = reply["rows"]!.AsArray()
        .Select(r => new ModelRow((string)r![0]!, (string)r[1]!, $"{r[2]!.GetValue<double>():0.0} GB")).ToList();

    async Task RefreshModelsAsync()
    {
        if (!Main.EngineReady) return;
        try { ShowModels(await Main.AskAsync("models.status", new() { ["models_dir"] = Main.ModelsDir })); }
        catch (EngineException e) { ModelNote.Text = e.Message; }
    }

    async void RefreshClicked(object sender, RoutedEventArgs e)
    {
        await RefreshModelsAsync();
        await Main.RefreshHealthAsync();
    }

    async void DownloadClicked(object sender, RoutedEventArgs e)
    {
        var name = (string)ModelPick.SelectedItem;
        Downloading = true;
        ShowButtons();
        ModelNote.Text = $"Downloading {name}…";
        (DownloadBar.Value, DownloadBar.Visibility) = (0, Visibility.Visible);
        try
        {
            ShowModels(await Main.AskAsync("models.download", new() { ["models_dir"] = Main.ModelsDir, ["model"] = name }));
            ModelNote.Text = $"{name} downloaded.";
        }
        catch (EngineException x)
        {
            if (Downloading) ModelNote.Text = x.Busy ? x.Message : $"Download failed: {x.Message} (run it again to resume)";
            await RefreshModelsAsync();
        }
        Downloading = false;
        DownloadBar.Visibility = Visibility.Collapsed;
        ShowButtons();
        await Main.RefreshHealthAsync();
    }

    public void OnProgress(JsonObject m)
    {
        double done = m["done"]!.GetValue<double>(), total = m["total"]!.GetValue<double>();
        if (!Downloading || total <= 0) return;
        DownloadBar.Value = done / total;
        ModelNote.Text = $"Downloading {(string)m["model"]!}: {done / 1e9:0.0} of {total / 1e9:0.0} GB";
    }

    async void RemoveClicked(object sender, RoutedEventArgs e)
    {
        var name = (string)ModelPick.SelectedItem;
        if (await Main.AskUserAsync($"Remove {name}?", $"Remove {name} from the model storage folder? You can download it again.", "Remove")
            != ContentDialogResult.Primary) return;
        try
        {
            ShowModels(await Main.AskAsync("models.delete", new() { ["models_dir"] = Main.ModelsDir, ["model"] = name }));
            ModelNote.Text = $"{name} removed.";
        }
        catch (EngineException x)
        {
            ModelNote.Text = x.Busy ? x.Message : $"Could not remove it: {x.Message}";
        }
        await Main.RefreshHealthAsync();
    }

    // --- remote, theme, GPU ---
    void RemoteChanged(object sender, RoutedEventArgs e)
    {
        RemoteBox.Visibility = Remote.IsChecked == true ? Visibility.Visible : Visibility.Collapsed;
        Main.FormChanged();
    }

    void RemoteIdLeft(object sender, RoutedEventArgs e) => Main.FormChanged();

    void ThemeChanged(object sender, SelectionChangedEventArgs e)
    {
        if (_filling || Theme.SelectedIndex < 0 || App.Window is null) return;
        Main.Saved.Theme = Theme.SelectedIndex == 1 ? "light" : "dark";
        FolderNote.Text = Main.SaveSettings() ?? "";
        Main.ApplyTheme();
    }

    async void GpuClicked(object sender, RoutedEventArgs e)
    {
        _checkingGpu = true;
        ShowButtons();
        SayGpu(InfoBarSeverity.Informational, "Checking the GPU. This loads the reader model, so it takes a while…");
        try
        {
            var r = await Main.AskAsync("gpu.check", new() { ["config"] = Main.CurrentForm().ToConfig() });
            SayGpu((bool)r["good"]! ? InfoBarSeverity.Success : InfoBarSeverity.Warning, (string)r["verdict"]!);
        }
        catch (EngineException x) { SayGpu(InfoBarSeverity.Warning, x.Busy ? x.Message : $"GPU check failed: {x.Message}"); }
        _checkingGpu = false;
        ShowButtons();
    }

    void SayGpu(InfoBarSeverity severity, string text)
    {
        (GpuNote.Severity, GpuNote.Message, GpuNote.IsOpen) = (severity, text, true);
        GpuNote.UpdateLayout();
        GpuNote.StartBringIntoView(); // it opens below the last button, often off the screen
    }

    void BackClicked(object sender, RoutedEventArgs e) => Main.ShowPage("scan");
}
