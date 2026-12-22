using System.ComponentModel;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Media.Imaging;
using VideoOCR.Core;

namespace VideoOCR;

/// <summary>A reading plus its thumbnail, loaded when the row first comes into view.</summary>
public sealed class ReviewRow : Reading, INotifyPropertyChanged
{
    bool _asked;

    public BitmapImage? Thumbnail { get; private set; }
    public Visibility MissingMark { get; private set; } = Visibility.Collapsed;
    public string FrameHint => $"Enlarge the frame at {TimeLabel}";
    public string CorrectionHint => $"Correction at {TimeLabel}";

    event PropertyChangedEventHandler? ThumbnailChanged;
    event PropertyChangedEventHandler? INotifyPropertyChanged.PropertyChanged
    {
        add { PropertyChanged += value; ThumbnailChanged += value; }
        remove { PropertyChanged -= value; ThumbnailChanged -= value; }
    }

    public async void LoadThumbnail(double scale)
    {
        if (_asked) return;
        _asked = true;
        try
        {
            Thumbnail = await Pictures.LoadAsync(Frame, (int)(110 * scale));
            ThumbnailChanged?.Invoke(this, new(nameof(Thumbnail)));
        }
        catch (Exception) // no such file, or not a picture
        {
            MissingMark = Visibility.Visible;
            ThumbnailChanged?.Invoke(this, new(nameof(MissingMark)));
        }
    }
}

static class Pictures
{
    /// <summary>A picture from a file stream, not a Uri: names may hold # or %. Width 0 keeps the full size.</summary>
    public static async Task<BitmapImage> LoadAsync(string path, int width = 0)
    {
        var bytes = await File.ReadAllBytesAsync(path);
        using var stream = new MemoryStream(bytes).AsRandomAccessStream();
        var image = new BitmapImage();
        if (width > 0) image.DecodePixelWidth = width;
        await image.SetSourceAsync(stream);
        return image;
    }
}
