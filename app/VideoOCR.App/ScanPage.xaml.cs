using System.Collections.ObjectModel;
using System.Text.Json.Nodes;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.Windows.Storage.Pickers;
using VideoOCR.Core;
using Windows.ApplicationModel.DataTransfer;

namespace VideoOCR;

/// <summary>One choice in a list: what the user reads, and the value the engine gets.</summary>
public sealed record Choice(string Label, object Value)
{
    public override string ToString() => Label;  // what RadioButtons shows
}

public sealed record VideoFile(string Name, string Path);

public sealed partial class ScanPage : UserControl
{
    public static readonly string[] VideoTypes = [".mp4", ".mov", ".avi", ".mkv"];
    public static readonly string[] Models = ["qwen3.5-9b", "qwen3-vl-8b", "glm-4.6v-flash"];
    static readonly Choice[] FrameSizes =
    [
        new("Full size: slowest, about 2 s a frame per model", 0),
        new("1024 px (recommended): about 2.7x faster; in tests every reading it changed was flagged", 1024),
        new("768 px: fastest, about 3.4x faster; in tests 1 of the 3 readings it changed was not flagged", 768),
    ];
    static readonly Choice[] Sampling = [new("Sharpest frame in each second", "laplacian"), new("First frame in each second", "first_frame")];
    static readonly Choice[] Filters =
    [
        new("None (recommended)", "unfiltered"), new("Greyscale", "greyscale"), new("Contrast boost", "contrast"),
        new("Black and white", "black_and_white"), new("Adaptive threshold", "adaptive"),
    ];

    readonly ObservableCollection<string> _dropped = [];

    public ScanPage()
    {
        InitializeComponent();
        DroppedList.ItemsSource = _dropped;
        FrameSize.ItemsSource = FrameSizes;
        SamplingMethod.ItemsSource = Sampling;
        FilterName.ItemsSource = Filters;
        LocalReader.ItemsSource = Models;
        LocalJudge.ItemsSource = Models;
        var d = new ScanForm();
        FormatMask.Text = d.FormatMask;
        AllowNegative.IsChecked = d.AllowNegative;
        Judge.IsChecked = d.Judge;
        TemporalCheck.IsChecked = d.TemporalCheck;
        RangeCheck.IsChecked = d.RangeCheck;
        FrameSize.SelectedIndex = Array.FindIndex(FrameSizes, c => c.Value.Equals(d.FrameLongSide));
        LocalReader.SelectedItem = d.LocalReader;
        LocalJudge.SelectedItem = d.LocalJudge;
        SamplesPerSecond.Value = d.SamplesPerSecond;
        SamplingMethod.SelectedIndex = Array.FindIndex(Sampling, c => c.Value.Equals(d.SamplingMethod));
        FilterName.SelectedIndex = Array.FindIndex(Filters, c => c.Value.Equals(d.FilterName));
        TemporalWindow.Value = d.TemporalWindow;
        TemporalCutoff.Value = d.TemporalCutoff;
        ChecksEnabled.IsChecked = d.ChecksEnabled;
        FormatCheck.IsChecked = d.FormatCheck;
        SystemPrompt.Text = d.SystemPrompt;
    }

    /// <summary>The chosen value; RadioButtons say "none" until they have been on screen, which means the default.</summary>
    static object Chosen(RadioButtons box, Choice[] choices, object fallback) =>
        box.SelectedIndex >= 0 ? choices[box.SelectedIndex].Value : fallback;

    static double? Number(NumberBox box) => double.IsNaN(box.Value) ? null : box.Value;

    /// <summary>The page's settings. An emptied number box counts as its default, except Min and Max.</summary>
    public ScanForm Form()
    {
        var d = new ScanForm();
        return d with
        {
            FormatMask = FormatMask.Text,
            AllowNegative = AllowNegative.IsChecked == true,
            Judge = Judge.IsChecked == true,
            TemporalCheck = TemporalCheck.IsChecked == true,
            RangeCheck = RangeCheck.IsChecked == true,
            RangeMin = Number(RangeMin),
            RangeMax = Number(RangeMax),
            FrameLongSide = (int)Chosen(FrameSize, FrameSizes, d.FrameLongSide),
            LocalReader = (string)LocalReader.SelectedItem,
            LocalJudge = (string)LocalJudge.SelectedItem,
            SamplesPerSecond = Number(SamplesPerSecond) ?? d.SamplesPerSecond,
            SamplingMethod = (string)Chosen(SamplingMethod, Sampling, d.SamplingMethod),
            FilterName = (string)((Choice)FilterName.SelectedItem).Value,
            TemporalWindow = (int)(Number(TemporalWindow) ?? d.TemporalWindow),
            TemporalCutoff = Number(TemporalCutoff) ?? d.TemporalCutoff,
            ChecksEnabled = ChecksEnabled.IsChecked == true,
            FormatCheck = FormatCheck.IsChecked == true,
            SystemPrompt = SystemPrompt.Text.ReplaceLineEndings("\n"),
        };
    }

    // --- videos ---
    static bool IsVideo(string path) => VideoTypes.Contains(Path.GetExtension(path), StringComparer.OrdinalIgnoreCase);

    /// <summary>Reads the input folder again; picks that still exist stay picked.</summary>
    public void RefreshVideos()
    {
        var keep = Picked.SelectedItems.Cast<VideoFile>().ToHashSet();
        List<VideoFile> files = [];
        try
        {
            if (Directory.Exists(App.Window?.InputDir ?? ""))
                files = [.. Directory.EnumerateFiles(App.Window!.InputDir).Where(IsVideo).Order(StringComparer.OrdinalIgnoreCase)
                            .Select(p => new VideoFile(Path.GetFileName(p), p))];
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        Picked.ItemsSource = files;
        foreach (var f in files.Where(keep.Contains)) Picked.SelectedItems.Add(f);
        Picked.Visibility = files.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    void RefreshClicked(object sender, RoutedEventArgs e) => RefreshVideos();

    void AddVideos(IEnumerable<string> paths)
    {
        foreach (var p in paths.Where(p => IsVideo(p) && !_dropped.Contains(p, StringComparer.OrdinalIgnoreCase))) _dropped.Add(p);
    }

    void DropOver(object sender, DragEventArgs e)
    {
        if (e.DataView.Contains(StandardDataFormats.StorageItems)) e.AcceptedOperation = DataPackageOperation.Copy;
    }

    async void Dropped(object sender, DragEventArgs e)
    {
        if (!e.DataView.Contains(StandardDataFormats.StorageItems)) return;
        AddVideos((await e.DataView.GetStorageItemsAsync()).Select(i => i.Path));
    }

    void DropRemoved(object sender, RoutedEventArgs e) => _dropped.Remove((string)((FrameworkElement)sender).Tag);

    async void BrowseClicked(object sender, RoutedEventArgs e)
    {
        var picker = new FileOpenPicker(App.Window.AppWindow.Id);
        foreach (var t in VideoTypes) picker.FileTypeFilter.Add(t);
        if (Directory.Exists(App.Window.InputDir)) picker.SuggestedStartFolder = App.Window.InputDir;
        AddVideos((await picker.PickMultipleFilesAsync()).Select(f => f.Path));
    }

    // --- start ---
    void ModelChanged(object sender, SelectionChangedEventArgs e)
    {
        if (LocalReader.SelectedItem is not null && LocalJudge.SelectedItem is not null) App.Window?.FormChanged();
    }

    public void ShowState() => StartButton.IsEnabled = App.Window.EngineReady && !App.Window.Live.Scanning;

    void Say(string? problem)
    {
        Problem.Text = problem ?? "";
        Problem.Visibility = problem is null ? Visibility.Collapsed : Visibility.Visible;
    }

    async void StartClicked(object sender, RoutedEventArgs e)
    {
        var videos = _dropped.Concat(Picked.SelectedItems.Cast<VideoFile>().Select(f => f.Path)).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
        var form = App.Window.CurrentForm();
        Say(form.Problem());
        if (form.Problem() is not null) return;
        App.Window.ShowPage("live");
        if (videos.Count == 0)
        {
            App.Window.Live.Say("No video selected. Go to Scan a video and add one.");
            return;
        }
        await App.Window.Live.StartAsync(videos, new JsonObject
        {
            ["videos"] = new JsonArray([.. videos.Select(v => (JsonNode?)v)]), ["config"] = form.ToConfig(),
        });
    }
}
