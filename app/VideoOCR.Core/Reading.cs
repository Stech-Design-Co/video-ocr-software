using System.ComponentModel;
using System.Globalization;
using System.Text.Json.Nodes;

namespace VideoOCR.Core;

/// <summary>One reading of a run, as the engine's runs.load gives it. Only the correction can change.</summary>
public class Reading : INotifyPropertyChanged
{
    string _correction = "";

    public double Time { get; init; }
    public string Frame { get; init; } = "";
    public string Text { get; init; } = "";
    public double? Confidence { get; init; }
    public IReadOnlyList<string> Flags { get; init; } = [];

    public string Correction
    {
        get => _correction;
        set
        {
            if (_correction == value) return;
            _correction = value;
            PropertyChanged?.Invoke(this, new(nameof(Correction)));
        }
    }

    public string TimeLabel => Label(Time);
    public string ConfidenceLabel => Confidence is { } c ? c.ToString("F3", CultureInfo.InvariantCulture) : "N/A";
    public string FlagsLabel => string.Join("; ", Flags);

    public event PropertyChangedEventHandler? PropertyChanged;

    /// <summary>mm:ss, plus the fraction when there is one (9.5 is 00:09.5).</summary>
    public static string Label(double seconds)
    {
        long ms = (long)Math.Round(seconds * 1000);
        var fraction = (ms % 1000).ToString("D3").TrimEnd('0');
        return $"{ms / 60_000:D2}:{ms / 1000 % 60:D2}" + (fraction == "" ? "" : "." + fraction);
    }

    public static T FromJson<T>(JsonNode row) where T : Reading, new() => new()
    {
        Time = row["t"]!.GetValue<double>(),
        Frame = row["frame"]!.GetValue<string>(),
        Text = row["read"]!.GetValue<string>(),
        Confidence = row["conf"]?.GetValue<double>(),
        Flags = [.. (row["flags"] as JsonArray ?? []).Select(f => f!.GetValue<string>())],
        Correction = row["corr"]?.GetValue<string>() ?? "",
    };
}

/// <summary>The Review table's order: v9's rules, ties in time order, Reverse turns the whole list around.</summary>
public static class ReviewOrder
{
    public static readonly string[] Choices = ["t", "Model reading", "Conf", "Flags", "Correction"];

    public static List<T> Apply<T>(IEnumerable<T> rows, bool flaggedOnly, string by, bool reverse) where T : Reading
    {
        Func<T, double> key = by switch
        {
            "Model reading" => r => double.TryParse(r.Text, NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : double.PositiveInfinity,
            "Conf" => r => r.Confidence ?? 2,
            "Flags" => r => -r.Flags.Count,
            "Correction" => r => r.Correction.Trim() != "" ? 0 : 1,
            _ => r => r.Time,
        };
        var shown = rows.Where(r => !flaggedOnly || r.Flags.Count > 0).OrderBy(key).ThenBy(r => r.Time).ToList();
        if (reverse) shown.Reverse();
        return shown;
    }
}
