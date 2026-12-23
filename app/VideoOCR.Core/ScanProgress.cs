namespace VideoOCR.Core;

/// <summary>How fast one pass reads, from its progress counts and the clock. The first reading starts it, so a model load
/// does not count; only the latest readings count, so a run that resumes from the cache soon shows the real speed.</summary>
public sealed class Pace
{
    const int Window = 30, Enough = 5;
    readonly Queue<(int Done, double At)> _seen = new();
    (int Done, double At) _last;

    public void Add(int done, double seconds)
    {
        double gap = seconds - _last.At;
        if (_seen.Count > 1 && gap > 0.2 && gap > 10 * (_last.At - _seen.Peek().At) / (_seen.Count - 1))
        {
            _seen.Clear(); // the cached readings are used up: only real ones tell the speed
            _seen.Enqueue(_last);
        }
        _seen.Enqueue(_last = (done, seconds));
        if (_seen.Count > Window) _seen.Dequeue();
    }

    /// <summary>Seconds a frame; null before the 5th.</summary>
    public double? PerFrame => _last.Done >= Enough && _seen.Peek() is var first && _last.Done > first.Done
        ? Math.Max(0, _last.At - first.At) / (_last.Done - first.Done) : null;
}

/// <summary>The Live page's numbers for the video being read.</summary>
public static class ScanProgress
{
    public static double Fraction(int done, int total) => total <= 0 ? 0 : Math.Clamp((double)done / total, 0, 1);

    /// <summary>With a second opinion the first read is the first half and it the second; without, the first read is all.</summary>
    public static double Overall(double first, double second, bool secondOpinion) => secondOpinion ? (first + second) / 2 : first;

    /// <summary>Rounded down: 100 only when everything is done.</summary>
    public static int Percent(double fraction) => (int)(Math.Clamp(fraction, 0, 1) * 100 + 1e-9);

    /// <summary>"About 2 min left"; empty without an estimate, or with one too large to mean anything.</summary>
    public static string TimeLeft(double? seconds)
    {
        if (seconds is not { } s || !(s >= 0 && s < 100 * 3600)) return "";
        if (s < 60) return "Less than a minute left";
        int minutes = (int)Math.Round(s / 60);
        return minutes < 60 ? $"About {minutes} min left"
            : minutes % 60 == 0 ? $"About {minutes / 60} h left" : $"About {minutes / 60} h {minutes % 60} min left";
    }
}
