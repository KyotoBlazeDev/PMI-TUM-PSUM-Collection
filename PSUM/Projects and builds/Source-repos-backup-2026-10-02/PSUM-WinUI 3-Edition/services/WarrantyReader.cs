using PSUM_WinUI_3_Edition.Models;
using System.Globalization;

namespace PSUM_WinUI_3_Edition.Services;

public sealed class WarrantyReader(IWmiQuery query)
{
    public WarrantyReader() : this(new WindowsWmiQuery()) { }

    public Task<(IReadOnlyList<WarrantyRecord> Records, IReadOnlyList<string> Errors)> ReadAsync() => Task.Run(() =>
    {
        var records = new List<WarrantyRecord>();
        var errors = new List<string>();
        foreach (string name in new[] { "Lenovo_WarrantyInformation", "Lenovo_WarrantyElement" })
        {
            var result = query.Query(@"ROOT\Lenovo", name);
            if (result.Error is not null) errors.Add(result.Error);
            foreach (var row in result.Rows)
                records.Add(new WarrantyRecord(name, row.Text("Name"), row.Text("Element"), row.Text("Type"),
                    row.Text("Description"), row.Text("StartDate"), row.Text("EndDate"), row.Text("Status"),
                    row.Text("ServiceLevel"), row.Text("Provider"), row.Text("LastUpdateTime"), row.Text("SerialNumber")));
        }
        return ((IReadOnlyList<WarrantyRecord>)records, (IReadOnlyList<string>)errors);
    });

    public static DateTime? ParseDate(string? text)
    {
        if (string.IsNullOrWhiteSpace(text)) return null;
        text = text.Trim();
        if (text.Length >= 8 && DateTime.TryParseExact(text[..8], "yyyyMMdd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var compact)) return compact;
        string[] formats = ["yyyy-MM-dd", "yyyy/MM/dd", "dd/MM/yyyy", "MM/dd/yyyy", "yyyy-MM-dd HH:mm:ss", "yyyy/MM/dd HH:mm:ss"];
        return DateTime.TryParseExact(text, formats, CultureInfo.InvariantCulture, DateTimeStyles.None, out var parsed) ? parsed : null;
    }
}
