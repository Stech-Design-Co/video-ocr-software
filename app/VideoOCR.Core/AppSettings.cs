using System.Text.Json;
using System.Text.Json.Serialization;

namespace VideoOCR.Core;

/// <summary>ui_settings.json beside the app: the same five keys as v9, and nothing else (never the API key).</summary>
public sealed class AppSettings
{
    [JsonPropertyName("input_dir")] public string InputDir { get; set; } = "";
    [JsonPropertyName("outputs_dir")] public string OutputsDir { get; set; } = "Outputs";
    [JsonPropertyName("models_dir")] public string ModelsDir { get; set; } = "models";
    [JsonPropertyName("theme")] public string Theme { get; set; } = "dark";
    [JsonPropertyName("live_open")] public bool LiveOpen { get; set; } = true;

    static readonly JsonSerializerOptions Format = new()
    {
        WriteIndented = true, RespectNullableAnnotations = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    };

    /// <summary>The saved settings; a missing or broken file gives the defaults.</summary>
    public static AppSettings Load(string path)
    {
        try { return JsonSerializer.Deserialize<AppSettings>(File.ReadAllText(path), Format) ?? new(); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException) { return new(); }
    }

    public void Save(string path) => File.WriteAllText(path, JsonSerializer.Serialize(this, Format));

    /// <summary>A folder as typed or pasted: spaces and the quotes of "Copy as path" dropped, ~ and %VARIABLES% expanded.</summary>
    public static string CleanFolder(string text)
    {
        var s = Environment.ExpandEnvironmentVariables(text.Trim().Trim('"').Trim('\'').Trim());
        return s == "~" || s.StartsWith("~\\") || s.StartsWith("~/")
            ? Environment.GetFolderPath(Environment.SpecialFolder.UserProfile) + s[1..] : s;
    }

    /// <summary>A name inside the app folder as a full path; a full path stays as it is. The engine takes full paths only.</summary>
    public static string FullPath(string appFolder, string folder) => Path.GetFullPath(Path.Combine(appFolder, folder));
}
