using System.Text.Json.Nodes;

namespace VideoOCR.Core;

/// <summary>Everything a scan can be told, with v9.5.9's defaults (a test compares them with the engine's own).</summary>
public sealed record ScanForm
{
    public string FormatMask { get; init; } = "NN.N";
    public bool AllowNegative { get; init; }
    public bool Judge { get; init; } = true;
    public bool TemporalCheck { get; init; } = true;
    public bool RangeCheck { get; init; }
    public double? RangeMin { get; init; }
    public double? RangeMax { get; init; }
    public int FrameLongSide { get; init; } = 1024;
    public string LocalReader { get; init; } = "qwen3.5-9b";
    public string LocalJudge { get; init; } = "glm-4.6v-flash";
    public double SamplesPerSecond { get; init; } = 1;
    public string SamplingMethod { get; init; } = "laplacian";
    public string FilterName { get; init; } = "unfiltered";
    public int TemporalWindow { get; init; } = 5;
    public double TemporalCutoff { get; init; } = 3.5;
    public bool ChecksEnabled { get; init; } = true;
    public bool FormatCheck { get; init; } = true;
    public string SystemPrompt { get; init; } = "Read the number on the digital display. Answer as JSON: {\"reading\": \"<number>\"}.";
    public bool Remote { get; init; }
    public string BaseUrl { get; init; } = "http://127.0.0.1:1234/v1";
    public string RemoteReader { get; init; } = "qwen/qwen3-vl-4b";
    public string RemoteJudge { get; init; } = "minicpm-v-4_5";
    public string ApiKey { get; init; } = "";
    public string JudgeSwapMode { get; init; } = "auto";
    public string OutputsDir { get; init; } = "Outputs";
    public string ModelsDir { get; init; } = "models";

    public string Reader => Remote ? RemoteReader : LocalReader;
    public string SecondOpinion => Remote ? RemoteJudge : LocalJudge;

    /// <summary>What stops this scan from starting, or null.</summary>
    public string? Problem() =>
        ChecksEnabled && Judge && string.Equals(Reader.Trim(), SecondOpinion.Trim(), StringComparison.OrdinalIgnoreCase)
            ? "The second opinion must come from a different model than the reader. Change one of them, or turn the second opinion off."
        : SamplesPerSecond <= 0 ? "Frames read per second of video must be more than 0." : null;

    /// <summary>The engine's setting names. Unknown names are refused there, so a typo can't pass silently.</summary>
    public JsonObject ToConfig() => new()
    {
        ["format_mask"] = FormatMask, ["allow_negative"] = AllowNegative, ["frame_long_side"] = FrameLongSide,
        ["samples_per_second"] = SamplesPerSecond, ["sampling_method"] = SamplingMethod, ["filter_name"] = FilterName,
        ["system_prompt"] = SystemPrompt, ["local_reader"] = LocalReader, ["local_judge"] = LocalJudge,
        ["backend"] = Remote ? "endpoint" : "local", ["base_url"] = BaseUrl, ["backend_model_id"] = RemoteReader,
        ["judge_model_id"] = RemoteJudge, ["api_key"] = ApiKey, ["outputs_dir"] = OutputsDir, ["models_dir"] = ModelsDir,
        ["validation.enabled"] = ChecksEnabled, ["validation.format_check"] = FormatCheck,
        ["validation.range_check"] = RangeCheck, ["validation.range_min"] = RangeMin, ["validation.range_max"] = RangeMax,
        ["validation.temporal_check"] = TemporalCheck, ["validation.temporal_window"] = TemporalWindow,
        ["validation.temporal_cutoff"] = TemporalCutoff, ["validation.judge"] = Judge,
        ["validation.judge_swap_mode"] = JudgeSwapMode,
    };
}
