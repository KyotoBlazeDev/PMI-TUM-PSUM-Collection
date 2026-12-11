using System.Globalization;
using System.Text.RegularExpressions;

namespace PSUM_WinUI_3_Edition.Services;

/// <summary>A detached row; no COM objects escape the query worker.</summary>
public sealed class WmiRow(IDictionary<string, object?> values)
{
    private readonly Dictionary<string, object?> fields = new(values, StringComparer.OrdinalIgnoreCase);
    public string? Text(params string[] names) => names.Select(n => fields.GetValueOrDefault(n))
        .Select(v => Convert.ToString(v, CultureInfo.InvariantCulture)?.Trim()).FirstOrDefault(v => !string.IsNullOrEmpty(v));

    public double? Number(params string[] names)
    {
        foreach (string name in names)
        {
            string? text = Text(name);
            if (text is null) continue;
            if (!double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out double result))
            {
                // Lenovo also returns labelled values such as "Capacity: 36,94 Wh".
                if (char.IsLetter(text[0]) && text.Contains(':')) text = text[(text.LastIndexOf(':') + 1)..];
                string token = Regex.Match(text, @"[+-]?\d+(?:[.,]\d+)*").Value;
                int dot = token.LastIndexOf('.'), comma = token.LastIndexOf(',');
                if (dot >= 0 && comma >= 0)
                    token = dot > comma ? token.Replace(",", "") : token.Replace(".", "").Replace(',', '.');
                else token = token.Replace(',', '.');
                if (!double.TryParse(token, NumberStyles.Float, CultureInfo.InvariantCulture, out result)) continue;
            }
            if (double.IsFinite(result)) return result;
        }
        return null;
    }

    public int? Integer(params string[] names) => Number(names) is double n && n >= 0 && n <= int.MaxValue ? (int)n : null;
    public bool Boolean(string name) => bool.TryParse(Text(name), out bool result) ? result : Number(name) is double n && n != 0;
    public bool? OptionalBoolean(string name) => bool.TryParse(Text(name), out bool result) ? result
        : Number(name) switch { 0 => false, 1 or -1 => true, _ => null };
}

public sealed record WmiQueryResult(IReadOnlyList<WmiRow> Rows, string? Error = null);

public interface IWmiQuery
{
    WmiQueryResult Query(string nameSpace, string className);
}

