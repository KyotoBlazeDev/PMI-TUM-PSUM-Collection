using System.Net;
using System.Text.RegularExpressions;

namespace PSUM_WinUI_3_Edition.Services;

/// <summary>Reads visible text from a local Lenovo Diagnostics export; never renders its HTML.</summary>
public static class LenovoDiagnosticsParser
{
    private static readonly string[] DetailLabels = ["Model", "BIOS Version", "Application Version", "Machine Type-Model",
        "Test Start Time & Date", "Test End Time & Date", "Chemistry", "Manufacturer", "Design voltage",
        "Full charge capacity", "Design capacity", "Firmware version", "Driver version"];
    private static readonly string[] CountLabels = ["Total modules tested", "Passed", "Failed", "Canceled", "Warning", "Not Applicable"];

    public static string Summarize(string html)
    {
        html = Regex.Replace(html, @"(?is)<(script|style|svg)\b[^>]*>.*?</\1\s*>", " ");
        var items = Regex.Replace(html, @"(?s)<[^>]+>", "\n").Split('\n')
            .Select(s => Regex.Replace(WebUtility.HtmlDecode(s), @"\s+", " ").Trim())
            .Where(s => s.Length > 0).ToArray();
        if (!items.Take(10).Any(s => s.Contains("Lenovo Diagnostics", StringComparison.OrdinalIgnoreCase)))
            throw new InvalidDataException("This does not appear to be a Lenovo Diagnostics HTML export.");

        var lines = new List<string>();
        string overall = items.Take(10).Select(s => Regex.Match(s, @" - (Passed|Failed|Canceled|Warning)$", RegexOptions.IgnoreCase))
            .FirstOrDefault(m => m.Success)?.Groups[1].Value ?? "Unknown";
        lines.Add($"Overall result: {overall}");
        string? code = AfterLabel(items, "Final Result Code");
        if (code is not null) lines.Add($"Final result code: {code}");
        var counts = items.Select(s => Regex.Match(s, @"^(Total modules tested|Passed|Failed|Canceled|Warning|Not Applicable):\s*(\d+)$", RegexOptions.IgnoreCase))
            .Where(m => m.Success).ToDictionary(m => m.Groups[1].Value, m => m.Groups[2].Value, StringComparer.OrdinalIgnoreCase);
        if (counts.Count > 0) lines.Add("Modules: " + string.Join(" · ", CountLabels.Where(counts.ContainsKey).Select(k => $"{k} {counts[k]}")));

        var details = DetailLabels.Select(label => (label, value: AfterLabel(items, label))).Where(pair => pair.value is not null).ToArray();
        if (details.Length > 0)
        {
            lines.Add(""); lines.Add("Report details");
            lines.AddRange(details.Select(pair => $"{pair.label}: {pair.value}"));
        }
        int start = Array.FindIndex(items, s => s == "Test Results");
        if (start >= 0)
        {
            var modules = new List<string>();
            for (int i = start + 1; i + 1 < items.Length && !items[i].StartsWith("Total modules tested:", StringComparison.OrdinalIgnoreCase); i += 2)
                if (IsResult(items[i + 1])) modules.Add($"{items[i]}: {items[i + 1]}");
            if (modules.Count > 0) { lines.Add(""); lines.Add("Module results"); lines.AddRange(modules); }
        }
        var tests = new List<string>();
        for (int i = 0; i + 1 < items.Length; i++)
        {
            var match = Regex.Match(items[i], @"^.+? - (.+ Test)$");
            var result = Regex.Match(items[i + 1], @"^(Passed|Failed|Canceled|Warning|Not Applicable)\b");
            if (!match.Success || !result.Success) continue;
            tests.Add($"{match.Groups[1].Value}: {result.Groups[1].Value}");
            int cursor = i + 2;
            while (cursor + 2 < items.Length && items[cursor].EndsWith(" -", StringComparison.Ordinal)
                && new[] { "Error", "Message", "Warning" }.Contains(items[cursor + 1].TrimEnd(':')))
            {
                tests.Add($"  {items[cursor + 1].TrimEnd(':')}: {items[cursor + 2]}");
                cursor += 3;
            }
        }
        if (tests.Count > 0) { lines.Add(""); lines.Add("Tests"); lines.AddRange(tests); }
        return string.Join(Environment.NewLine, lines);
    }

    private static bool IsResult(string value) => value is "Passed" or "Failed" or "Canceled" or "Warning" or "Not Applicable";

    private static string? AfterLabel(string[] items, string label)
    {
        for (int i = 0; i + 1 < items.Length; i++)
            if (string.Equals(items[i].TrimEnd(':'), label, StringComparison.OrdinalIgnoreCase))
                return items[i + 1].TrimStart(':', ' ');
        return null;
    }
}
