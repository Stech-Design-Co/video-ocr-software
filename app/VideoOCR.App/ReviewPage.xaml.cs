using System.Text.Json.Nodes;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using VideoOCR.Core;
using Windows.System;

namespace VideoOCR;

public sealed record RunItem(string Name, string Path);

public sealed partial class ReviewPage : UserControl
{
    const string Hint = "Click a frame to enlarge it here. Type a correction in the last column, then Save.";

    List<ReviewRow> _rows = [];
    Dictionary<string, string> _saved = [];  // corrections in the sheet, by frame file name
    RunItem? _run;
    string? _folder;                         // opened with "Open a results folder…"; null shows the output folder
    int _loads;                              // counts requests to load a run: only the newest may show
    bool _filling;                           // the page is setting its own controls: not a user's choice

    public ReviewPage()
    {
        InitializeComponent();
        Table.AddHandler(DoubleTappedEvent, new DoubleTappedEventHandler(CorrectionDoubleTapped), true); // true: a text box keeps its double-taps to itself
        _filling = true;
        SortBy.ItemsSource = ReviewOrder.Choices;
        SortBy.SelectedIndex = 0;
        _filling = false;
        ToScanButton.Click += (_, _) => App.Window.ShowPage("scan");
    }

    Dictionary<string, string> Typed() =>
        _rows.Where(r => r.Correction.Trim() != "").GroupBy(r => System.IO.Path.GetFileName(r.Frame)) // grouped: a row copied in Excel has the same frame
            .ToDictionary(g => g.Key, g => g.Last().Correction.Trim());

    public bool Unsaved
    {
        get
        {
            var typed = Typed();
            return typed.Count != _saved.Count || typed.Any(c => _saved.GetValueOrDefault(c.Key) != c.Value);
        }
    }

    static async Task<List<RunItem>> RunsAsync(string? folder)
    {
        var reply = folder is null ? await App.Window.AskAsync("runs.list", new() { ["outputs_dir"] = App.Window.OutputsDir })
            : await App.Window.AskAsync("runs.open", new() { ["folder"] = folder });
        return [.. reply["runs"]!.AsArray().Select(r => new RunItem((string)r!["name"]!, (string)r["path"]!))];
    }

    /// <summary>A fresh look at the output folder: the newest run. Unsaved corrections keep their run on screen, and
    /// a folder the user opened keeps the run chosen there.</summary>
    public async Task OpenAsync()
    {
        ShowFolder();
        var folder = _folder;
        try
        {
            var runs = await RunsAsync(folder);
            if (folder != _folder) return; // another folder was opened meanwhile
            bool keep = _run is not null && Unsaved;
            if (keep && !runs.Contains(_run!)) runs.Insert(0, _run!);
            var show = keep || (_folder is not null && _run is not null && runs.Contains(_run)) ? _run : runs.FirstOrDefault();
            ShowRuns(runs, show);
            if (runs.Count == 0) (_run, _rows, _saved) = (null, [], []);
            else if (!keep && !await LoadAsync(show!, folder)) ShowRuns(runs, _run);
        }
        catch (EngineException e)
        {
            _filling = true;
            RunPick.SelectedItem = _run; // the run whose rows are on screen, not the one that failed
            _filling = false;
            EmptyBox.Visibility = Visibility.Collapsed;
            Body.Visibility = Visibility.Visible;
            Message.Text = e.Message;
        }
    }

    void ShowRuns(List<RunItem> runs, RunItem? chosen)
    {
        _filling = true;
        RunPick.ItemsSource = runs;
        RunPick.SelectedItem = chosen;
        _filling = false;
        EmptyBox.Visibility = runs.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        Body.Visibility = runs.Count == 0 ? Visibility.Collapsed : Visibility.Visible;
    }

    // --- a folder from anywhere ---
    /// <summary>The folder on screen, as the path box shows it.</summary>
    string Shown => AppSettings.PlainFolder(_folder ?? App.Window.OutputsDir);

    void ShowFolder(string? problem = null)
    {
        BackToRunsButton.Visibility = _folder is null ? Visibility.Collapsed : Visibility.Visible;
        if (problem is null) FolderPath.Text = Shown; // with a problem, what was typed stays to be put right
        FolderProblem.Text = problem ?? "";
        FolderProblem.Visibility = problem is null ? Visibility.Collapsed : Visibility.Visible;
    }

    async void OpenFolderClicked(object sender, RoutedEventArgs e)
    {
        if (await App.Window.PickFolderAsync(_folder ?? App.Window.OutputsDir) is { } folder) await OpenFolderAsync(folder);
    }

    /// <summary>Shows the results in `folder`; the output folder itself means going back to it. The setting stays.</summary>
    async Task OpenFolderAsync(string folder)
    {
        if (!System.IO.Path.IsPathFullyQualified(folder))
        {
            ShowFolder($"Not a full folder path: {folder}");
            return;
        }
        if (AppSettings.SameFolder(folder, App.Window.OutputsDir))
        {
            if (await LeaveFolderAsync()) await OpenAsync();
            else ShowFolder();
            return;
        }
        if (!await MayLeaveAsync())
        {
            ShowFolder();
            return;
        }
        try
        {
            var runs = await RunsAsync(folder);
            if (!await LoadAsync(runs[0], folder)) return;
            ShowFolder();
            ShowRuns(runs, runs[0]);
        }
        catch (EngineException x) // the results on screen stay
        {
            ShowFolder(x.Message);
        }
    }

    async void FolderKey(object sender, KeyRoutedEventArgs e)
    {
        if (e.Key == VirtualKey.Escape) ShowFolder();
        if (e.Key != VirtualKey.Enter) return;
        e.Handled = true;
        var typed = AppSettings.CleanFolder(FolderPath.Text);
        if (typed == "") ShowFolder();
        else await OpenFolderAsync(AppSettings.PlainFolder(typed));
    }

    void FolderLeft(object sender, RoutedEventArgs e)
    {
        // the box's own menu (to paste) takes the focus too
        if (FolderPath.ContextFlyout is { IsOpen: true } || FolderPath.SelectionFlyout is { IsOpen: true }) return;
        ShowFolder();
    }

    /// <summary>Back to the runs of the output folder. False when unsaved corrections made the user stay.</summary>
    public async Task<bool> LeaveFolderAsync()
    {
        if (_folder is null) return true;
        if (!await MayLeaveAsync()) return false;
        (_folder, _run, _rows, _saved) = (null, null, [], []);
        Table.ItemsSource = null;
        _loads++;
        return true;
    }

    async void BackToRunsClicked(object sender, RoutedEventArgs e)
    {
        if (await LeaveFolderAsync()) await OpenAsync();
    }

    /// <summary>Shows a run of `folder` (null: the output folder). A long run takes seconds to load: false when another one
    /// was asked for meanwhile, or something was typed in the one on screen.</summary>
    async Task<bool> LoadAsync(RunItem run, string? folder)
    {
        int load = ++_loads;
        var before = Typed();
        var reply = await App.Window.AskAsync("runs.load", new() { ["run"] = run.Path });
        if (load != _loads || Typed() is var now && (now.Count != before.Count || now.Any(c => before.GetValueOrDefault(c.Key) != c.Value))) return false;
        _rows = [.. reply["rows"]!.AsArray().Select(r => Reading.FromJson<ReviewRow>(r!))];
        foreach (var row in _rows) ((Reading)row).PropertyChanged += (_, _) => ShowCorrectionCount();
        _saved = Typed();
        (_run, _folder) = (run, folder);
        int missing = (int)reply["missing"]!;
        Message.Text = _folder is null || missing == 0 ? "" : $"{missing} of {_rows.Count} frames are missing from this folder.";
        PreviewText.Text = Hint;
        Preview.Source = null;
        ShowTable();
        ShowCorrectionCount();
        return true;
    }

    void ShowTable()
    {
        var shown = ReviewOrder.Apply(_rows, FlaggedOnly.IsChecked == true, (string)SortBy.SelectedItem, Reverse.IsChecked == true);
        Table.ItemsSource = shown;
        CountText.Text = $"{shown.Count} of {_rows.Count} readings";
        bool nothing = FlaggedOnly.IsChecked == true && _rows.Count > 0 && shown.Count == 0;
        NothingFlagged.Visibility = nothing ? Visibility.Visible : Visibility.Collapsed;
        TableCard.Visibility = PreviewPane.Visibility = nothing ? Visibility.Collapsed : Visibility.Visible; // no rows, no frames to enlarge
        ShowAllButton.Content = _rows.Count == 1 ? "Show 1 reading" : $"Show all {_rows.Count} readings";
    }

    void ShowAllClicked(object sender, RoutedEventArgs e)
    {
        FlaggedOnly.IsChecked = false;
        ShowTable();
    }

    void ShowCorrectionCount() => CorrectionCount.Text = $"{Typed().Count} corrections (model readings are kept as read)";

    /// <summary>True when it is fine to leave the run: nothing unsaved, or the user saved or dropped it.</summary>
    public async Task<bool> MayLeaveAsync()
    {
        if (!Unsaved) return true;
        var answer = await App.Window.AskUserAsync("Save your corrections?",
            $"The corrections typed for {_run!.Name} are not saved yet.", "Save", "Don't save");
        return answer == ContentDialogResult.Secondary || (answer == ContentDialogResult.Primary && await SaveAsync());
    }

    async void RunPicked(object sender, SelectionChangedEventArgs e)
    {
        if (_filling || RunPick.SelectedItem is not RunItem run || run == _run) return;
        try
        {
            if (await MayLeaveAsync()) await LoadAsync(run, _folder);
        }
        catch (EngineException x)
        {
            Message.Text = x.Message;
        }
        _filling = true;
        RunPick.SelectedItem = _run;  // still the old one if the user stayed, or loading failed
        _filling = false;
    }

    void ViewChanged(object sender, RoutedEventArgs e)
    {
        if (!_filling) ShowTable();
    }

    async void RefreshClicked(object sender, RoutedEventArgs e)
    {
        if (!await MayLeaveAsync()) return;
        foreach (var r in _rows) r.Correction = _saved.GetValueOrDefault(System.IO.Path.GetFileName(r.Frame), "");
        await OpenAsync();
    }

    async void SaveClicked(object sender, RoutedEventArgs e) => await SaveAsync();

    async Task<bool> SaveAsync()
    {
        if (_run is null) return true;
        var typed = Typed();
        try
        {
            var fields = new JsonObject(typed.Select(c => KeyValuePair.Create(c.Key, (JsonNode?)c.Value)));
            var reply = await App.Window.AskAsync("runs.save_corrections", new() { ["run"] = _run.Path, ["corrections"] = fields });
            _saved = typed;
            Message.Text = $"Saved {typed.Count} corrections to {System.IO.Path.GetFileName((string)reply["sheet"]!)}";
            return true;
        }
        catch (EngineException e)
        {
            Message.Text = $"Could not save: {e.Message}";
            return false;
        }
    }

    void RowShown(ListViewBase sender, ContainerContentChangingEventArgs e)
    {
        if (!e.InRecycleQueue) ((ReviewRow)e.Item).LoadThumbnail(XamlRoot?.RasterizationScale ?? 1);
    }

    async void FrameClicked(object sender, RoutedEventArgs e)
    {
        var row = (ReviewRow)((FrameworkElement)sender).DataContext;
        try
        {
            Preview.Source = await Pictures.LoadAsync(row.Frame);
            PreviewText.Text = $"{row.TimeLabel}  ·  read {row.Text}";
        }
        catch (Exception x) when (x is IOException or UnauthorizedAccessException or System.Runtime.InteropServices.COMException)
        {
            Preview.Source = null;
            PreviewText.Text = $"{row.TimeLabel}: the frame can't be opened ({x.Message.Replace(@"\\?\", "")})";
        }
    }

    // Typing replaces what is there, so the box starts with everything selected; a double-click edits it.
    TextBox? _toSelect; // focused, but nothing selected or typed yet

    void CorrectionFocusing(UIElement sender, GettingFocusEventArgs e) => _toSelect = (TextBox)sender;

    void CorrectionFocused(object sender, RoutedEventArgs e) => DispatcherQueue.TryEnqueue(() => SelectOnce((TextBox)sender)); // after the click has placed the caret

    /// <summary>Once per visit: a selection that came after the first key would let the second one wipe it.</summary>
    void SelectOnce(TextBox box)
    {
        if (_toSelect != box) return;
        _toSelect = null;
        box.SelectAll();
    }

    void CorrectionDoubleTapped(object sender, DoubleTappedRoutedEventArgs e)
    {
        if (FocusManager.GetFocusedElement(XamlRoot) is not TextBox box) return;
        _toSelect = null;
        DispatcherQueue.TryEnqueue(() => box.Select(box.Text.Length, 0));
    }

    void CorrectionKey(object sender, KeyRoutedEventArgs e)
    {
        SelectOnce((TextBox)sender);
        int step = e.Key switch { VirtualKey.Enter or VirtualKey.Down => 1, VirtualKey.Up => -1, _ => 0 };
        if (step == 0) return;
        e.Handled = true; // also at the ends, where nothing moves
        FocusRow((ReviewRow)((FrameworkElement)sender).DataContext, step);
    }

    /// <summary>The correction box `step` rows from this one, as the table shows them.</summary>
    void FocusRow(ReviewRow row, int step)
    {
        int next = Table.Items.IndexOf(row) + step;
        if (next < 0 || next >= Table.Items.Count) return;
        Table.ScrollIntoView(Table.Items[next]);
        Table.UpdateLayout();
        if (Table.ContainerFromIndex(next) is { } container && Find<TextBox>(container) is { } box) box.Focus(FocusState.Keyboard);
    }

    static T? Find<T>(DependencyObject parent) where T : DependencyObject
    {
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(parent); i++)
        {
            var child = VisualTreeHelper.GetChild(parent, i);
            if ((child as T ?? Find<T>(child)) is { } found) return found;
        }
        return null;
    }
}
