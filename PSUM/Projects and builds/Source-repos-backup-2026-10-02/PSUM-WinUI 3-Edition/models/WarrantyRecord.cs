namespace PSUM_WinUI_3_Edition.Models;

public sealed record WarrantyRecord(string Source, string? Name, string? Element, string? Type,
    string? Description, string? StartDate, string? EndDate, string? Status,
    string? ServiceLevel, string? Provider, string? LastUpdateTime, string? SerialNumber);
