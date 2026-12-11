namespace PSUM_WinUI_3_Edition.Models;

/// <summary>One battery pack. Null means unavailable; power is negative while discharging.</summary>
public sealed record BatteryData
{
    public int? Id { get; set; }
    public string? InstanceName { get; set; }
    public int? RemainingPercent { get; set; }
    public int? CycleCount { get; set; }
    public double? DesignWh { get; set; }
    public double? FullWh { get; set; }
    public double? RemainingWh { get; set; }
    public double? VoltageV { get; set; }
    public double? PowerW { get; set; }
    public double? TemperatureC { get; set; }
    public bool Charging { get; set; }
    public bool Discharging { get; set; }
    public bool ChargingStateKnown { get; set; }
    public bool? PowerOnline { get; set; }
    public bool TemperatureFromWindows { get; set; }
    public string? LenovoStatus { get; set; }
    public string? LenovoCondition { get; set; }
    public bool LenovoIdentityVerified { get; set; }
    public bool RelativeUnits { get; set; }
    public bool StaleLenovoSnapshot { get; set; }
    public bool CycleFromWindows { get; set; }
    public string? Manufacturer { get; set; }
    public string? Fru { get; set; }
    public string? CachedLenovoFru { get; set; }
    public string? Serial { get; set; }
    public string? LenovoSerial { get; set; }
    public string? WindowsSerial { get; set; }
    public string? Barcode { get; set; }
    public string? Chemistry { get; set; }
    public string? Firmware { get; set; }
    public string? Status { get; set; }
    public string? LenovoHealth { get; set; }
    public string Source { get; set; } = "Unavailable";
}

