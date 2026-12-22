namespace VideoOCR.Core;

/// <summary>Which files a scan takes, from a drop, a picker or the input folder.</summary>
public static class VideoList
{
    public static readonly string[] Types = [".mp4", ".mov", ".avi", ".mkv"];

    public static bool IsVideo(string path) => Types.Contains(Path.GetExtension(path), StringComparer.OrdinalIgnoreCase);

    /// <summary>Adds the videos not in the list yet, in order. Returns what can't be scanned: folders, other files,
    /// and things without a place on disk (inside a zip, on a phone).</summary>
    public static List<string> Add(ICollection<string> list, IEnumerable<string> paths)
    {
        List<string> refused = [];
        foreach (var p in paths)
        {
            if (!IsVideo(p) || !File.Exists(p) || !Path.IsPathFullyQualified(p)) refused.Add(p);
            else if (!list.Contains(p, StringComparer.OrdinalIgnoreCase)) list.Add(p);
        }
        return refused;
    }

    /// <summary>The videos to scan: dropped ones, then picked ones, each once.</summary>
    public static List<string> Merge(IEnumerable<string> dropped, IEnumerable<string> picked) =>
        [.. dropped.Concat(picked).Distinct(StringComparer.OrdinalIgnoreCase)];
}
