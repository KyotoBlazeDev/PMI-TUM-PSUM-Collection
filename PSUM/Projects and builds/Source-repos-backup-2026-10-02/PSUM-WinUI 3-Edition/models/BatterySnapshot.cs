namespace PSUM_WinUI_3_Edition.Models;

public sealed record BatterySnapshot(
    IReadOnlyList<BatteryData> Batteries,
    bool WindowsAvailable,
    bool LenovoAvailable,
    DateTimeOffset CollectedAt,
    string Warning,
    IReadOnlyList<string> Diagnostics,
    SystemPowerData? SystemPower = null);

/// <summary>System-wide power values, never assigned to an individual battery.</summary>
public sealed record SystemPowerData(bool? AcOnline, int? RemainingPercent, int? RemainingSeconds);

public sealed record BatteryHealth(double? CapacityPercent, double? WearPercent,
    double? EnergyFillPercent, bool Inconsistent, string Classification);

