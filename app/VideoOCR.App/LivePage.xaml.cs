using System.Collections.ObjectModel;
using System.Diagnostics;
using System.Globalization;
using System.Text.Json.Nodes;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using VideoOCR.Core;

namespace VideoOCR;

public sealed partial class LivePage : UserControl
{
    const int ForceAfterSeconds = 15;

    readonly ObservableCollection<Reading> _rows = [];
    readonly DispatcherTimer _clock = new() { Interval = TimeSpan.FromSeconds(1) };
    readonly Stopwatch _elapsed = new();
    string _where = "", _stage = "";
    int _current, _total, _flagged;
    double? _low;
    bool _swap;
    DateTime? _cancelledAt;
    string? _run;  // folder of the video being read, or the last one; null until its first reading

    public bool Scanning { get; private set; }

    public LivePage()
    {
        InitializeComponent();
        Table.ItemsSource = _rows;
        _clock.Tick += (_, _) => ShowStatus();
    }

    static void Show(UIElement e, bool on) => e.Visibility = on ? Visibility.Visible : Visibility.Collapsed;

    public void ShowSaved(AppSettings saved) => TableBox.IsExpanded = saved.LiveOpen;

    public void Say(string text)
    {
        if (!Scanning) Status.Text = text;
    }

    public async Task StartAsync(List<string> videos, JsonObject command)
    {
        if (Scanning) return;
        Scanning = true;  // before the reply: events may come first
        _rows.Clear();
        (_flagged, _current, _total, _low, _swap, _cancelledAt) = (0, 0, 0, null, false, null);
        (_where, _stage) = ($"{Path.GetFileName(videos[0])} (1 of {videos.Count})", "");
        Log.Text = Note.Text = "";
        Show(DiscardButton, false);
        Show(SaveButton, false);
        Show(ForceButton, false);
        Show(CancelButton, true);
        (CancelButton.Content, CancelButton.IsEnabled) = ("Cancel", true);
        _elapsed.Restart();
        _clock.Start();
        ShowStatus();
        ShowCounts();
        App.Window.Scan.ShowState();
        App.Window.Settings.ScanChanged();
        try
        {
            await App.Window.AskAsync("scan.start", command);
        }
        catch (EngineException e)
        {
            if (Scanning) End(e.Busy ? e.Message : $"ERROR - {e.Message}");
        }
    }

    public async void OnEvent(string name, JsonObject m)
    {
        switch (name)
        {
            case "scan.video":
                _where = $"{(string)m["name"]!} ({(int)m["i"]!} of {(int)m["n"]!})";
                (_stage, _current, _total, _low, _run) = ("", 0, 0, null, null);
                _rows.Clear();
                break;
            case "scan.progress":
                var stage = (string)m["stage"]!;
                if (stage == "sampling" && _rows.Count > 0) return; // frames are being read already: show that count
                _swap = false;
                _stage = stage switch { "sampling" => "Sampling…", "reading" => "Reading…", "judging" => "Judging…", "validating" => "Validating…", _ => stage };
                (_current, _total) = ((int)m["current"]!, (int)m["total"]!);
                break;
            case "scan.reading":
                var row = Reading.FromJson<Reading>(m);
                _rows.Add(row);
                _low = row.Confidence is { } c ? Math.Min(_low ?? c, c) : _low;
                _run = Path.GetDirectoryName(Path.GetDirectoryName(row.Frame));
                break;
            case "scan.log":
                Log.Text += (Log.Text == "" ? "" : "\r") + (string)m["line"]!;
                break;
            case "scan.waiting_swap":
                _swap = true;
                break;
            case "scan.flagged":
                _flagged += (int)m["count"]!;
                break;
            case "scan.video_done":
                _run = Path.GetDirectoryName((string)m["sheet"]!);
                await ShowFlagsAsync(_run!);
                break;
            case "scan.done":
                End($"Done in {Clock()}.", 1);
                break;
            case "scan.cancelled":
                bool partial = (bool)m["partial"]!;
                End(partial ? "Cancelled. Keep the partial results, or discard them?" : "Cancelled before the first frame was read.");
                Show(DiscardButton, partial);
                Show(SaveButton, partial);
                break;
            case "scan.error":
                End($"ERROR - {(string)m["message"]!}");
                break;
        }
        ShowStatus();
        ShowCounts();
    }

    /// <summary>The finished video's rows again, now with their flags.</summary>
    async Task ShowFlagsAsync(string run)
    {
        try
        {
            var rows = (await App.Window.AskAsync("runs.load", new() { ["run"] = run }))["rows"]!.AsArray();
            if (_run != run) return; // the next video has begun
            _rows.Clear();
            foreach (var r in rows) _rows.Add(Reading.FromJson<Reading>(r!));
            ShowCounts();
        }
        catch (EngineException e)
        {
            Note.Text = $"The flags can't be shown here: {e.Message}";
        }
    }

    string Clock() => _elapsed.Elapsed.ToString(@"hh\:mm\:ss\.fff", CultureInfo.InvariantCulture);

    void ShowStatus()
    {
        if (!Scanning) return;
        Status.Text = _swap
            ? $"{_where}  ·  Back-end pass complete. Load the second-opinion model on the server, then click Continue."
            : _stage == "" ? $"Starting: loading the model for {_where}…  ·  {Clock()}"
            : $"{_where}  ·  {_stage} {_current} of {_total}  ·  {Clock()}";
        Bar.Value = _swap ? 1 : _total > 0 ? (double)_current / _total : 0;
        Show(ContinueButton, _swap);
        Show(ForceButton, _cancelledAt is { } t && (DateTime.UtcNow - t).TotalSeconds >= ForceAfterSeconds);
    }

    void ShowCounts()
    {
        ReadCount.Text = _rows.Count.ToString(CultureInfo.InvariantCulture);
        FlagCount.Text = _flagged.ToString(CultureInfo.InvariantCulture);
        LowConfidence.Text = _low?.ToString("F3", CultureInfo.InvariantCulture) ?? "–";
    }

    void End(string text, double bar = 0)
    {
        Scanning = false;
        _clock.Stop();
        _elapsed.Stop();
        _swap = false;
        _cancelledAt = null;
        Status.Text = text;
        Bar.Value = bar;
        foreach (var b in new[] { CancelButton, ForceButton, ContinueButton }) Show(b, false);
        App.Window.Scan.ShowState();
        App.Window.Settings.ScanChanged();
    }

    public void EngineGone()
    {
        if (Scanning) End("The engine stopped before the scan finished. Scan the same video again to carry on from the readings already made.");
        Show(DiscardButton, false);
        Show(SaveButton, false);
    }

    async void ContinueClicked(object sender, RoutedEventArgs e)
    {
        _swap = false;
        ShowStatus();
        await TryAsync("scan.continue");
    }

    async void CancelClicked(object sender, RoutedEventArgs e)
    {
        (CancelButton.Content, CancelButton.IsEnabled) = ("Cancelling…", false);
        _cancelledAt = DateTime.UtcNow;
        await TryAsync("scan.cancel");
    }

    async void ForceClicked(object sender, RoutedEventArgs e) => await App.Window.ForceStopAsync();

    async void DiscardClicked(object sender, RoutedEventArgs e)
    {
        Show(DiscardButton, false);
        Show(SaveButton, false);
        if (await TryAsync("scan.discard_partial") is not null) Note.Text = "Discarded. No spreadsheet written.";
    }

    async void SaveClicked(object sender, RoutedEventArgs e)
    {
        SaveButton.IsEnabled = DiscardButton.IsEnabled = false;
        if (await TryAsync("scan.save_partial") is { } r)
        {
            Note.Text = (string?)r["sheet"] is { } sheet ? $"Saved PARTIAL results: {sheet}" : "Nothing to save.";
            Show(DiscardButton, false);
            Show(SaveButton, false);
        }
        SaveButton.IsEnabled = DiscardButton.IsEnabled = true; // a save that failed can be tried again
    }

    async Task<JsonObject?> TryAsync(string command)
    {
        try
        {
            return await App.Window.AskAsync(command);
        }
        catch (EngineException e)
        {
            Note.Text = e.Message;
            return null;
        }
    }

    void Open(string? path)
    {
        if (path is null) Note.Text = "Nothing to open yet. Scan a video first.";
        else MainWindow.OpenInWindows(path);
    }

    void SheetClicked(object sender, RoutedEventArgs e) => Open(!Directory.Exists(_run) ? null
        : Directory.EnumerateFiles(_run, "*.xlsx").Where(p => !Path.GetFileName(p).StartsWith("~$"))
            .OrderBy(p => p.EndsWith("_PARTIAL.xlsx")).FirstOrDefault());

    void FolderClicked(object sender, RoutedEventArgs e) => Open(Directory.Exists(_run) ? _run : null);

    async void ReviewClicked(object sender, RoutedEventArgs e)
    {
        await App.Window.Review.LeaveFolderAsync(); // this scan's results, not a folder opened earlier
        App.Window.ShowPage("review");
    }

    void TableOpened(Expander sender, ExpanderExpandingEventArgs e) => RememberTable(true);

    void TableClosed(Expander sender, ExpanderCollapsedEventArgs e) => RememberTable(false);

    static void RememberTable(bool open)
    {
        if (App.Window is null || App.Window.Saved.LiveOpen == open) return;
        App.Window.Saved.LiveOpen = open;
        App.Window.SaveSettings();
    }
}
