using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using PSUM_WinUI_3_Edition.Models;

namespace PSUM_WinUI_3_Edition.Services;

public sealed record BatteryHistoryPoint(string PackKey, DateTime Day, double? CapacityPercent, int? Cycles, double? TemperatureC);

/// <summary>One local reading per pack per day. Only a hash of the pack identity is persisted.</summary>
public sealed class BatteryHistoryStore
{
    private readonly string _path;
    private readonly SemaphoreSlim _gate = new(1, 1);

    public BatteryHistoryStore(string? path = null) => _path = path ?? Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PSUM", "battery-history.json");

    public async Task RecordAsync(BatterySnapshot snapshot)
    {
        if (!snapshot.WindowsAvailable) return;
        await _gate.WaitAsync();
        try
        {
            var points = await ReadAsync();
            var day = snapshot.CollectedAt.LocalDateTime.Date;
            foreach (var battery in snapshot.Batteries)
            {
                string? key = GetPackKey(battery);
                if (key is null || battery.StaleLenovoSnapshot) continue;
                var health = BatteryHealthAnalyzer.Analyze(battery);
                double? capacity = health.Inconsistent ? null : health.CapacityPercent;
                int? cycles = battery.CycleFromWindows || battery.LenovoIdentityVerified ? battery.CycleCount : null;
                double? temperature = battery.TemperatureFromWindows ? battery.TemperatureC : null;
                if (capacity is null && cycles is null && temperature is null) continue;
                var previous = points.FirstOrDefault(p => p.PackKey == key && p.Day.Date == day);
                if (previous is not null)
                {
                    capacity ??= previous.CapacityPercent;
                    cycles ??= previous.Cycles;
                    temperature ??= previous.TemperatureC;
                }
                points.RemoveAll(p => p.PackKey == key && p.Day.Date == day);
                points.Add(new(key, day, capacity, cycles, temperature));
            }
            points.RemoveAll(p => p.Day.Date < day.AddDays(-365));
            Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
            string temp = _path + ".tmp";
            await File.WriteAllTextAsync(temp, JsonSerializer.Serialize(points));
            File.Move(temp, _path, true);
        }
        finally { _gate.Release(); }
    }

    public async Task<IReadOnlyList<BatteryHistoryPoint>> GetAsync(BatteryData battery)
    {
        string? key = GetPackKey(battery);
        if (key is null) return [];
        await _gate.WaitAsync();
        try { return (await ReadAsync()).Where(p => p.PackKey == key).OrderBy(p => p.Day).ToArray(); }
        finally { _gate.Release(); }
    }

    private async Task<List<BatteryHistoryPoint>> ReadAsync()
    {
        if (!File.Exists(_path)) return [];
        try { return JsonSerializer.Deserialize<List<BatteryHistoryPoint>>(await File.ReadAllTextAsync(_path)) ?? []; }
        catch (JsonException) { throw new InvalidDataException("Battery history file is invalid."); }
    }

    public static string? GetPackKey(BatteryData battery)
    {
        string? identity = !string.IsNullOrWhiteSpace(battery.WindowsSerial) ? "serial:" + battery.WindowsSerial
            : !string.IsNullOrWhiteSpace(battery.InstanceName) ? "instance:" + battery.InstanceName
            : battery.LenovoIdentityVerified && !string.IsNullOrWhiteSpace(battery.LenovoSerial) ? "serial:" + battery.LenovoSerial : null;
        if (identity is null) return null;
        return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(identity.Trim().ToUpperInvariant())));
    }
}
