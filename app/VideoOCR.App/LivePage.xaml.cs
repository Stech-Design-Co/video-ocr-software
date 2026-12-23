using System.Collections.ObjectModel;
using System.Diagnostics;
using System.Globalization;
using System.Text.Json.Nodes;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using VideoOCR.Core;

namespace VideoOCR;

public sealed partial class LivePage : UserControl
{
    const int ForceAfterSeconds = 15;

    readonly ObservableCollection<Reading> _rows = [];
    readonly DispatcherTimer _clock = new() { Interval = TimeSpan.FromSeconds(1) };
    readonly Stopwatch _elapsed = new();
    readonly Dictionary<int, string> _problems = [];  // by video number: warnings and failures, one line each
    (int Done, int Total) _pick, _first, _second;
    Pace _firstPace = new(), _secondPace = new();
    string _stage = "";               // "", sampling, reading, judging or validating
    string? _loading;                 // what a model load shows, until the next progress
    string _name = "";
    int _video, _videos, _flagged;
    double? _low;
    bool _swap, _failed, _secondOpinion, _secondAsked;
    bool _began;                      // the engine took the scan: until then the page keeps the last one
    DateTime? _cancelledAt;
    string? _run, _lastRun;  // folder of the video being read, or the last one; null until its first reading

    public bool Scanning { get; private set; }

    public LivePage()
    {
        InitializeComponent();
        Table.ItemsSource = _rows;
        _clock.Tick += (_, _) =>
        {
            ShowStatus();
            ShowProgress();
        };
    }

    static void Show(UIElement e, bool on) => e.Visibility = on ? Visibility.Visible : Visibility.Collapsed;

    public void ShowSaved(AppSettings saved)
    {
        TableBox.IsExpanded = saved.LiveOpen;
        ProgressRow.IsChecked = saved.ProgressOpen;
    }

    public void Say(string text)
    {
        if (!Scanning) SetStatus(text);
    }

    public async Task StartAsync(List<string> videos, JsonObject command)
    {
        if (Scanning) return;
        (Scanning, _began) = (true, false);  // before the reply: events may come first
        (_videos, _swap, _loading, _cancelledAt) = (videos.Count, false, null, null);
        var config = command["config"]!;
        _secondAsked = (bool)config["validation.enabled"]! && (bool)config["validation.judge"]!;
        Show(ForceButton, false);
        Show(CancelButton, true);
        (CancelButton.Content, CancelButton.IsEnabled) = ("Cancel", true);
        _elapsed.Restart();
        _clock.Start();
        ShowStatus();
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
                if ((int)m["i"]! == 1) NewScan(); // only now: a refused Start leaves the last scan as it was
                (_video, _videos, _name) = ((int)m["i"]!, (int)m["n"]!, (string)m["name"]!);
                (_lastRun, _run) = (_run ?? _lastRun, null);
                (_stage, _loading, _low, _flagged, _failed) = ("", null, null, 0, false);
                _pick = _first = _second = default;
                (_firstPace, _secondPace) = (new(), new());
                _rows.Clear();
                break;
            case "scan.loading":
                _loading = $"Loading {((string)m["role"]! == "judge" ? "second opinion" : "reader")} ({(string)m["model"]!})…";
                break;
            case "scan.progress":
                (_swap, _loading) = (false, null);
                Progressed((string)m["stage"]!, (int)m["current"]!, (int)m["total"]!);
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
            case "scan.warning":
                AddProblem($"{_name}: {(string)m["message"]!}");
                break;
            case "scan.video_failed":
                (_failed, _loading, _run) = (true, null, _lastRun);
                AddProblem($"{(string)m["name"]!} could not be read: {(string)m["message"]!}");
                break;
            case "scan.video_done":
                _run = Path.GetDirectoryName((string)m["sheet"]!);
                await ShowFlagsAsync(_run!);
                break;
            case "scan.done":
                if (!_failed) Progressed("validating", 0, 1); // full
                int unread = m["failed"]?.AsArray().Count ?? 0;
                End($"Done in {Clock()}." + (unread > 0 ? $" {unread} of {_videos} videos could not be read." : ""));
                break;
            case "scan.cancelled":
                bool partial = (bool)m["partial"]!;
                End(partial ? "Cancelled. Keep the partial results, or discard them?" : "Cancelled. There was nothing to save.");
                Show(DiscardButton, partial);
                Show(SaveButton, partial);
                break;
            case "scan.error":
                End($"ERROR - {(string)m["message"]!}");
                break;
        }
        ShowStatus();
        ShowProgress();
        ShowCounts();
    }

    /// <summary>The engine took the scan: what the last one left goes.</summary>
    void NewScan()
    {
        (_began, _secondOpinion, _run, _lastRun) = (true, _secondAsked, null, null);
        Log.Text = Note.Text = "";
        _problems.Clear();
        Problems.IsOpen = false;
        Show(DiscardButton, false);
        Show(SaveButton, false);
        Show(ProgressBox, true);
    }

    /// <summary>Frames are picked while the first ones are read, so each pass counts on its own.</summary>
    void Progressed(string stage, int current, int total)
    {
        if (stage == "sampling")
        {
            _pick = (current, total);
            if (_stage == "") _stage = stage;
            return;
        }
        _stage = stage;
        if (stage == "reading")
        {
            _first = (current, total);
            _firstPace.Add(current, _elapsed.Elapsed.TotalSeconds);
            return;
        }
        // the passes before this one are done, whatever the video's header guessed
        int frames = stage == "judging" ? total : Math.Max(_first.Total, _second.Total);
        _pick = _first = (frames, frames);
        if (stage == "judging")
        {
            _second = (current, total);
            _secondPace.Add(current, _elapsed.Elapsed.TotalSeconds);
        }
        else _second = (frames, frames);
    }

    double? SecondsLeft()
    {
        if (!Scanning || _swap || _loading is not null || _cancelledAt is not null) return null;
        return _stage switch
        {
            "reading" => _firstPace.PerFrame * (_first.Total - _first.Done + (_secondOpinion ? _first.Total : 0)),
            "judging" => _secondPace.PerFrame * (_second.Total - _second.Done),
            _ => null,
        };
    }

    void ShowProgress()
    {
        if (!_began) return;
        ProgressTitle.Text = $"{_name} ({_video} of {_videos})";
        AutomationProperties.SetName(ProgressRow, ProgressTitle.Text);
        double overall = ScanProgress.Overall(ScanProgress.Fraction(_first.Done, _first.Total), ScanProgress.Fraction(_second.Done, _second.Total), _secondOpinion);
        OverallBar.Value = overall;
        Percent.Text = $"{ScanProgress.Percent(overall)}%";
        var left = ScanProgress.TimeLeft(SecondsLeft());
        Times.Text = $"{_elapsed.Elapsed.ToString(@"h\:mm\:ss", CultureInfo.InvariantCulture)} elapsed" + (left == "" ? "" : $"  ·  {left}");
        Show(Divider, _secondOpinion);
        Show(SecondRow, _secondOpinion);
        ShowStage(PickBar, PickDone, _pick);
        ShowStage(FirstBar, FirstDone, _first);
        ShowStage(SecondBar, SecondDone, _second);
    }

    static void ShowStage(ProgressBar bar, TextBlock count, (int Done, int Total) stage)
    {
        bar.Value = ScanProgress.Fraction(stage.Done, stage.Total);
        count.Text = stage.Total == 0 ? "Waiting" : $"{stage.Done} of {Math.Max(stage.Done, stage.Total)}";
    }

    void AddProblem(string line)
    {
        _problems[_video] = _problems.TryGetValue(_video, out var had) ? $"{had} {line}" : line;
        Problems.Message = string.Join("\n", _problems.Values);
        Problems.IsOpen = true;
    }

    /// <summary>The finished video's rows again, now with their flags.</summary>
    async Task ShowFlagsAsync(string run)
    {
        int video = _video;
        try
        {
            var rows = (await App.Window.AskAsync("runs.load", new() { ["run"] = run }))["rows"]!.AsArray();
            if (_run != run || _video != video) return; // the next video has begun, or already failed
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

    void SetStatus(string text)
    {
        Status.Text = text;
        Show(Status, text != "");
    }

    void ShowStatus()
    {
        if (!Scanning) return;
        SetStatus(_swap ? "Back-end pass complete. Load the second-opinion model on the server, then click Continue."
            : _loading ?? (_stage == "" ? "Starting…" : ""));
        Show(ContinueButton, _swap);
        Show(ForceButton, _cancelledAt is { } t && (DateTime.UtcNow - t).TotalSeconds >= ForceAfterSeconds);
    }

    void ShowCounts()
    {
        ReadCount.Text = _rows.Count.ToString(CultureInfo.InvariantCulture);
        FlagCount.Text = _flagged.ToString(CultureInfo.InvariantCulture);
        LowConfidence.Text = _low?.ToString("F3", CultureInfo.InvariantCulture) ?? "–";
    }

    void End(string text)
    {
        Scanning = false;
        _clock.Stop();
        _elapsed.Stop();
        _swap = false;
        _loading = null;
        _cancelledAt = null;
        SetStatus(text);
        ShowProgress();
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

    void ProgressToggled(object sender, RoutedEventArgs e)
    {
        bool open = ProgressRow.IsChecked == true;
        Show(Stages, open);
        if (App.Window is null || App.Window.Saved.ProgressOpen == open) return;
        App.Window.Saved.ProgressOpen = open;
        App.Window.SaveSettings();
    }

    static void RememberTable(bool open)
    {
        if (App.Window is null || App.Window.Saved.LiveOpen == open) return;
        App.Window.Saved.LiveOpen = open;
        App.Window.SaveSettings();
    }
}
