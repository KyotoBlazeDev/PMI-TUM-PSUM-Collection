using PSUM_WinUI_3_Edition.Models;

namespace PSUM_WinUI_3_Edition.Services;

public static class BatteryHealthAnalyzer
{
    public static BatteryHealth Analyze(BatteryData? battery)
    {
        double? capacity = null, fill = null;
        if (battery is null || battery.RelativeUnits) return new(null, null, null, false, "N/A");
        if (Positive(battery.FullWh) && Positive(battery.DesignWh))
            capacity = Finite(battery.FullWh / battery.DesignWh * 100);
        if (battery.RemainingWh >= 0 && Positive(battery.FullWh))
            fill = Finite(battery.RemainingWh / battery.FullWh * 100);
        bool inconsistent = fill is < 0 or > 100 ||
            (fill.HasValue && battery.RemainingPercent is >= 0 and <= 100 &&
             Math.Abs(fill.Value - battery.RemainingPercent.Value) >= 15);
        if (inconsistent) return new(null, null, null, true, "UNCERTAIN");
        return new(capacity, capacity.HasValue ? Math.Max(0, 100 - capacity.Value) : null,
            fill, false, capacity switch { >= 80 => "GOOD", >= 60 => "DEGRADED", not null => "WORN", _ => "N/A" });
    }

    private static bool Positive(double? n) => n > 0 && double.IsFinite(n.Value);
    private static double? Finite(double? n) => n.HasValue && double.IsFinite(n.Value) ? n : null;
}

