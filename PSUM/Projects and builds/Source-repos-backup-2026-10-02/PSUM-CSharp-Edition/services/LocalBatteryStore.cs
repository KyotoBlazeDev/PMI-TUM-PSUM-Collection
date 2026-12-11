using System.Text;
using System.Text.Json;
using PSUM_CSharp_Edition.Models;

namespace PSUM_CSharp_Edition.Services;

public sealed record MonitoringSettings(int RefreshSeconds = 30, bool RecordHistory = true)
{
    public static readonly int[] Intervals = [0, 15, 30, 60, 300];
    public MonitoringSettings Validated() => this with { RefreshSeconds = Intervals.Contains(RefreshSeconds) ? RefreshSeconds : 30 };
}

/// <summary>Local settings and bounded, identifier-free JSON Lines history.</summary>
public sealed class LocalBatteryStore(string? directory = null)
{
    public string DirectoryPath { get; } = directory ?? Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KyotoBlazeDev", "PSUM CSharp Edition");
    private readonly SemaphoreSlim historyGate = new(1, 1);
    private const long MaxHistoryBytes = 5 * 1024 * 1024;

    public MonitoringSettings LoadSettings()
    {
        string path = Path.Combine(DirectoryPath, "settings.json");
        return File.Exists(path)
            ? (JsonSerializer.Deserialize<MonitoringSettings>(File.ReadAllText(path)) ?? new()).Validated()
            : new();
    }

    public void SaveSettings(MonitoringSettings settings)
    {
        Directory.CreateDirectory(DirectoryPath);
        string path = Path.Combine(DirectoryPath, "settings.json");
        string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.WriteAllText(temporary, JsonSerializer.Serialize(settings.Validated()), new UTF8Encoding(false));
            File.Move(temporary, path, true);
        }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
    }

    public async Task AppendAsync(BatterySnapshot snapshot, CancellationToken cancellationToken = default)
    {
        if (snapshot.Batteries.Count == 0) return;
        // Whitelist scalar telemetry. Never serialize BatteryData or arbitrary provider text.
        var lines = snapshot.Batteries.Select((battery, index) =>
        {
            var health = BatteryHealthAnalyzer.Analyze(battery);
            double? Finite(double? value) => value.HasValue && double.IsFinite(value.Value) ? value : null;
            return JsonSerializer.Serialize(new
            {
                schema_version = 1, collected_at = snapshot.CollectedAt.ToUniversalTime(), pack_ordinal = index + 1,
                source = battery.Source.StartsWith("Lenovo WMI +", StringComparison.Ordinal) ? "windows_lenovo"
                    : battery.Source.StartsWith("Windows", StringComparison.Ordinal) ? "windows"
                    : battery.Source == "Lenovo WMI" ? "lenovo_cached" : "unavailable",
                state = battery.Charging && battery.Discharging ? "inconsistent"
                    : battery.Charging ? "charging" : battery.Discharging ? "discharging"
                    : battery.ChargingStateKnown ? "idle" : "unknown",
                remaining_percent = battery.RemainingPercent, cycle_count = battery.CycleCount,
                design_wh = Finite(battery.DesignWh), full_wh = Finite(battery.FullWh), remaining_wh = Finite(battery.RemainingWh),
                voltage_v = Finite(battery.VoltageV), power_w = Finite(battery.PowerW), temperature_c = Finite(battery.TemperatureC),
                capacity_percent = health.CapacityPercent, wear_percent = health.WearPercent,
                inconsistent = health.Inconsistent, relative_units = battery.RelativeUnits,
                stale_lenovo_snapshot = battery.StaleLenovoSnapshot, cycle_from_windows = battery.CycleFromWindows,
                charging_state_known = battery.ChargingStateKnown, power_online = battery.PowerOnline,
                temperature_from_windows = battery.TemperatureFromWindows
            });
        });
        string payload = string.Join('\n', lines) + "\n";
        await historyGate.WaitAsync(cancellationToken);
        try
        {
            Directory.CreateDirectory(DirectoryPath);
            string path = Path.Combine(DirectoryPath, "history.jsonl");
            if (File.Exists(path) && new FileInfo(path).Length + Encoding.UTF8.GetByteCount(payload) > MaxHistoryBytes)
                File.Move(path, Path.Combine(DirectoryPath, "history.previous.jsonl"), true);
            // Separate an interrupted final record from future observations.
            bool needsNewline = false;
            if (File.Exists(path))
            {
                using var file = File.OpenRead(path);
                if (file.Length > 0) { file.Seek(-1, SeekOrigin.End); needsNewline = file.ReadByte() != '\n'; }
            }
            await File.AppendAllTextAsync(path, (needsNewline ? "\n" : "") + payload, new UTF8Encoding(false), cancellationToken);
        }
        finally { historyGate.Release(); }
    }
}
