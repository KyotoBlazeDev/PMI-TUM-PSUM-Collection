using PSUM_WinUI_3_Edition.Models;
using PSUM_WinUI_3_Edition.Services;

static WmiRow Row(params (string Key, object Value)[] values) => new(values.ToDictionary(v => v.Key, v => (object?)v.Value));
static void Check(bool condition, string name)
{
    if (!condition) throw new Exception($"FAILED: {name}");
    Console.WriteLine($"PASS: {name}");
}

var fixture = new Fixture();
fixture.Set("BatteryStaticData", Row(("InstanceName", "a"), ("Tag", 7), ("DesignedCapacity", 50000)),
    Row(("InstanceName", "b"), ("Tag", 7), ("DesignedCapacity", 80000)));
fixture.Set("BatteryFullChargedCapacity", Row(("InstanceName", "b"), ("Tag", 7), ("FullChargedCapacity", 60000)),
    Row(("InstanceName", "a"), ("Tag", 7), ("FullChargedCapacity", 40000)),
    Row(("InstanceName", "other"), ("Tag", 7), ("FullChargedCapacity", 999000)),
    Row(("Tag", 7), ("FullChargedCapacity", 999000)));
fixture.Set("BatteryStatus", Row(("InstanceName", "b"), ("Tag", 7), ("RemainingCapacity", 40000)),
    Row(("InstanceName", "a"), ("Tag", 7), ("RemainingCapacity", 20000)));
fixture.Set("Win32_Battery", Row(("EstimatedChargeRemaining", 20)), Row(("EstimatedChargeRemaining", 90)));
var collector = new BatteryCollector(fixture);
var snapshot = collector.Collect();
Check(snapshot.Batteries.Count == 2 && snapshot.Batteries[0].FullWh == 40 && snapshot.Batteries[1].FullWh == 60,
    "same tags keep full capacity with the correct named device");
Check(snapshot.Batteries[0].RemainingWh == 20 && snapshot.Batteries[1].RemainingWh == 40,
    "reordered live rows update the correct pack");
Check(snapshot.Batteries.All(b => b.RemainingPercent is null), "ambiguous Win32 percentages remain unavailable");
fixture.Set("BatteryStatus", Row(("Tag", 7), ("RemainingCapacity", 999000)));
fixture.Calls.Clear();
var live = await collector.CollectLiveAsync(snapshot);
Check(live.Batteries[0].RemainingWh == 20 && live.Batteries[1].RemainingWh == 40,
    "ambiguous tag-only live row is rejected");
Check(fixture.Calls.All(c => c is "BatteryStatus" or "Win32_Battery" or "BatteryTemperature"), "live polling queries only Windows live classes");
var fallback = new Fixture();
fallback.Set("Win32_Battery", Row(("DeviceID", "slot-a"), ("EstimatedChargeRemaining", 20)),
    Row(("DeviceID", "slot-b"), ("EstimatedChargeRemaining", 90)));
var fallbackCollector = new BatteryCollector(fallback);
var fallbackSnapshot = fallbackCollector.Collect();
fallback.Set("Win32_Battery", Row(("DeviceID", "slot-b"), ("EstimatedChargeRemaining", 80)),
    Row(("DeviceID", "slot-a"), ("EstimatedChargeRemaining", 30)));
var fallbackLive = await fallbackCollector.CollectLiveAsync(fallbackSnapshot);
Check(fallbackLive.Batteries.Select(b => b.RemainingPercent).SequenceEqual(new int?[] { 30, 80 }),
    "Win32-only multi-pack percentages follow device identity, not row order");

var historyPath = Path.Combine(Path.GetTempPath(), $"psum-history-test-{Guid.NewGuid():N}.json");
try
{
    var history = new BatteryHistoryStore(historyPath);
    var recorded = new BatteryData { WindowsSerial = "test-serial", InstanceName = "test-pack", FullWh = 40, DesignWh = 50,
        CycleCount = 100, CycleFromWindows = true, TemperatureC = 32, TemperatureFromWindows = true };
    var historySnapshot = new BatterySnapshot([recorded], true, false, DateTimeOffset.Now, "", []);
    await history.RecordAsync(historySnapshot);
    await history.RecordAsync(historySnapshot with { Batteries = [recorded with { FullWh = 39, TemperatureC = null, TemperatureFromWindows = false }] });
    var readings = await history.GetAsync(recorded);
    Check(readings.Count == 1 && readings[0].CapacityPercent == 78 && readings[0].TemperatureC == 32,
        "same-day history updates capacity and preserves available metrics");
    Check(!File.ReadAllText(historyPath).Contains("test-serial"), "history does not store raw serial numbers");
    await history.RecordAsync(historySnapshot with { WindowsAvailable = false });
    Check((await history.GetAsync(recorded)).Count == 1, "unavailable telemetry does not add history");
}
finally { if (File.Exists(historyPath)) File.Delete(historyPath); }

var alertPath = Path.Combine(Path.GetTempPath(), $"psum-alert-test-{Guid.NewGuid():N}.json");
try
{
    var monitor = new BatteryAlertMonitor(alertPath);
    var clock = DateTimeOffset.Now;
    var pack = new BatteryData { WindowsSerial = "alert-pack", InstanceName = "pack", FullWh = 37, DesignWh = 50,
        TemperatureC = 46, TemperatureFromWindows = true };
    var key = BatteryHistoryStore.GetPackKey(pack)!;
    var lowSnapshot = new BatterySnapshot([pack], true, false, clock, "", [], new(false, 19, null));
    var first = monitor.Evaluate(lowSnapshot, new Dictionary<string, double> { [key] = 80 }, clock);
    Check(first.New.Count(a => a.Key == "low") == 1 && first.New.Any(a => a.Key.StartsWith("health:")),
        "low charge and meaningful health drop alert on first detection");
    Check(monitor.Evaluate(lowSnapshot, new Dictionary<string, double> { [key] = 80 }, clock.AddMinutes(1)).New.Count == 0,
        "unchanged conditions do not repeat alerts");
    var sustained = monitor.Evaluate(lowSnapshot, new Dictionary<string, double> { [key] = 80 }, clock.AddMinutes(3));
    Check(sustained.New.Any(a => a.Key.StartsWith("hot:")), "high temperature requires three minutes of readings");
    await monitor.SaveAsync();
    var reloaded = new BatteryAlertMonitor(alertPath);
    await reloaded.LoadAsync();
    Check(reloaded.Evaluate(lowSnapshot, new Dictionary<string, double> { [key] = 80 }, clock.AddMinutes(4)).New.Count == 0,
        "notification deduplication survives restart");
    var recovered = lowSnapshot with { SystemPower = new(false, 30, null), Batteries = [pack with { TemperatureC = 40 }] };
    reloaded.Evaluate(recovered, new Dictionary<string, double> { [key] = 80 }, clock.AddMinutes(5));
    Check(reloaded.Evaluate(lowSnapshot, new Dictionary<string, double> { [key] = 80 }, clock.AddMinutes(6)).New.Any(a => a.Key == "low"),
        "low charge rearms after recovery");
    reloaded.Settings.WindowsNotificationsEnabled = false;
    await reloaded.SaveAsync();
    var disabled = new BatteryAlertMonitor(alertPath);
    await disabled.LoadAsync();
    Check(!disabled.Settings.WindowsNotificationsEnabled, "Windows notification opt-out survives restart");
}
finally { if (File.Exists(alertPath)) File.Delete(alertPath); }

sealed class Fixture : IWmiQuery
{
    private readonly Dictionary<string, IReadOnlyList<WmiRow>> _rows = new();
    public List<string> Calls { get; } = [];
    public void Set(string name, params WmiRow[] rows) => _rows[name] = rows;
    public WmiQueryResult Query(string nameSpace, string className)
    {
        Calls.Add(className);
        return new(_rows.GetValueOrDefault(className) ?? []);
    }
}
