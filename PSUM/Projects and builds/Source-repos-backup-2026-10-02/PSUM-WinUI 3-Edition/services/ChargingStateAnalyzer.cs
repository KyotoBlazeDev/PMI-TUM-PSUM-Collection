using PSUM_WinUI_3_Edition.Models;

namespace PSUM_WinUI_3_Edition.Services;

public sealed record ChargingAssessment(string Status, string? Advisory);

public static class ChargingStateAnalyzer
{
    // PSUM advisory threshold only; not a Lenovo firmware cutoff or a diagnosis.
    public const double ElevatedTemperatureC = 45;

    public static ChargingAssessment Analyze(BatteryData battery, bool? acOnline)
    {
        bool elevated = battery.TemperatureC is double temperature && double.IsFinite(temperature) && temperature >= ElevatedTemperatureC;
        bool onAc = (battery.PowerOnline ?? acOnline) == true;
        string status = battery.Charging && battery.Discharging ? "Charging state inconsistent"
            : battery.Charging ? "Charging" : battery.Discharging ? "Discharging"
            : battery.ChargingStateKnown ? "Idle" : "Charging state unavailable";
        string? advisory = null;
        bool idleOnAc = onAc && battery.ChargingStateKnown && !battery.Charging && !battery.Discharging;
        if (idleOnAc)
        {
            advisory = "AC connected; battery is not charging. Charge thresholds, conservation settings, or firmware policy may be responsible.";
            string? reason = battery.LenovoIdentityVerified && !battery.StaleLenovoSnapshot
                ? PauseReason(battery.LenovoStatus) ?? PauseReason(battery.LenovoCondition) : null;
            if (reason is not null)
            {
                status = $"Charging paused / {reason} (Lenovo cached report)";
                advisory = "Lenovo's cached report names a charging-pause reason; its current applicability is not confirmed.";
            }
        }
        if (elevated)
        {
            string temperatureNote = !battery.TemperatureFromWindows
                ? "Cached Lenovo battery temperature elevated; current temperature is unavailable."
                : idleOnAc
                    ? "Battery temperature elevated — charging may be temporarily suspended. Temperature alone does not confirm thermal protection."
                    : "Battery temperature elevated. Temperature alone does not confirm thermal protection.";
            advisory = temperatureNote + (advisory is null ? "" : " " + advisory);
        }
        return new(status, advisory);
    }

    // Exact, explicit English reports only. Never interpret unknown/localized/numeric
    // values, "NoActivity", "Overheated", or a negated thermal phrase as a pause reason.
    private static string? PauseReason(string? report) => report?.Trim().ToLowerInvariant() switch
    {
        "charging paused / thermal protection" or "charging suspended due to temperature" => "thermal protection",
        "charging paused / charge threshold" or "charging stopped at charge threshold" => "charge threshold",
        "charging paused / conservation mode" => "conservation mode",
        "charging paused / firmware policy" => "firmware policy",
        _ => null
    };
}

