using PSUM_CSharp_Edition.Models;
using PSUM_CSharp_Edition.Services;

if (args.Contains("--live"))
{
    var live = await new BatteryCollector().CollectAsync();
    Console.WriteLine($"Packs={live.Batteries.Count}; Windows={live.WindowsAvailable}; Lenovo={live.LenovoAvailable}");
    Console.WriteLine(live.Warning);
    foreach (var pack in live.Batteries)
        Console.WriteLine($"Source={pack.Source}; Charge={pack.RemainingPercent}; FullWh={pack.FullWh}; State={pack.Status}");
    foreach (string diagnostic in live.Diagnostics) Console.WriteLine(diagnostic);
    return;
}

int checks = 0;
void Check(bool condition, string name)
{
    if (!condition) throw new Exception(name);
    checks++; Console.WriteLine($"PASS: {name}");
}
WmiRow Row(params (string Name, object Value)[] values) => new(values.ToDictionary(v => v.Name, v => (object?)v.Value));
Fixture Fixtures() => new();
BatterySnapshot Collect(Fixture fixture) => new BatteryCollector(fixture).Collect();
var data = Fixtures();
data.Set("BatteryStaticData", Row(("InstanceName", "a"), ("Tag", 7), ("DesignedCapacity", 50000)),
    Row(("InstanceName", "b"), ("Tag", 7), ("DesignedCapacity", 80000)));
data.Set("BatteryFullChargedCapacity", Row(("InstanceName", "b"), ("Tag", 7), ("FullChargedCapacity", 60000)),
    Row(("InstanceName", "a"), ("Tag", 7), ("FullChargedCapacity", 40000)),
    Row(("InstanceName", "other"), ("Tag", 7), ("FullChargedCapacity", 999000)),
    Row(("Tag", 7), ("FullChargedCapacity", 999000)));
data.Set("Win32_Battery", Row(("EstimatedChargeRemaining", 20)), Row(("EstimatedChargeRemaining", 90)));
var snapshot = Collect(data);
Check(snapshot.Batteries.Count == 2 && snapshot.Batteries[0].FullWh == 40 && snapshot.Batteries[1].FullWh == 60,
    "same tags, reordered instances and unrelated rows preserve identity");
Check(snapshot.Batteries.All(b => b.RemainingPercent is null), "ambiguous Win32 rows are not assigned");
data = Fixtures();
data.Set("Win32_Battery", Row(("EstimatedChargeRemaining", 20)), Row(("EstimatedChargeRemaining", 90)));
Check(Collect(data).Batteries.Select(b => b.RemainingPercent).SequenceEqual(new int?[] { 20, 90 }), "Win32-only multi-pack fallback");
data = Fixtures();
data.Set("BatteryStaticData", Row(("InstanceName", "a"), ("SerialNumber", "new"), ("DesignedCapacity", 50000)));
data.Set("BatteryCycleCount", Row(("InstanceName", "a"), ("CycleCount", 10)));
data.Set("Lenovo_Battery", Row(("SerialNumber", "old"), ("CycleCount", 418), ("FRU", "old-part"), ("Health", "Good")));
var battery = Collect(data).Batteries.Single();
Check(battery.StaleLenovoSnapshot && battery.CycleCount == 10 && battery.Fru is null && battery.LenovoHealth is null,
    "replacement rejects stale Lenovo data and retains Windows cycles");
data.Set("Lenovo_Battery", Row(("SerialNumber", "NEW"), ("CycleCount", 418), ("FRU", "part"), ("FullChargeCapacity", 36.94)));
battery = Collect(data).Batteries.Single();
Check(!battery.StaleLenovoSnapshot && battery.CycleCount == 10 && battery.Fru == "part" && battery.FullWh is null,
    "unique serial merge is case-insensitive and does not copy cached capacities");
data.Set("Lenovo_Battery", Row(("FRU", "unverified"), ("CycleCount", 418)));
battery = Collect(data).Batteries.Single();
Check(battery.CachedLenovoFru == "unverified" && battery.Fru is null, "missing serial keeps FRU explicitly unverified");
data.Set("Lenovo_Battery", Row(("SerialNumber", "new"), ("FRU", "first")), Row(("SerialNumber", "new"), ("FRU", "second")));
Check(Collect(data).Batteries.Single().Fru is null, "duplicate Lenovo serials do not merge");
data = Fixtures();
data.Set("BatteryStaticData", Row(("InstanceName", "a"), ("Capabilities", 0x40000000), ("DesignedCapacity", 50000)));
data.Set("BatteryStatus", Row(("InstanceName", "a"), ("RemainingCapacity", 20000), ("Rate", 10000), ("Discharging", true)));
battery = Collect(data).Batteries.Single();
Check(battery.RelativeUnits && battery.DesignWh is null && battery.RemainingWh is null && battery.PowerW is null,
    "relative units are never labelled Wh or W");
data.Set("BatteryStaticData", Row(("InstanceName", "a")));
battery = Collect(data).Batteries.Single();
Check(battery.PowerW == -10, "discharge power retains sign");
data.Set("BatteryStatus", Row(("InstanceName", "a"), ("Rate", 2147483648d), ("Voltage", 4294967295d)));
battery = Collect(data).Batteries.Single();
Check(battery.PowerW is null && battery.VoltageV is null, "Windows unknown sentinels are unavailable");
Check(BatteryChemistry.Decode("1313818956") == "Lithium-ion" && BatteryChemistry.Decode("8", true) == "Lithium polymer",
    "driver FourCC and CIM chemistry");
Check(BatteryChemistry.Decode("99", true) == "99" && BatteryChemistry.Decode("future") == "future", "unknown chemistry preserved");
Check(Row(("Capacity", "Capacity: 36,94 Wh")).Number("Capacity") == 36.94 &&
    Row(("Capacity", "1.234,56 mWh")).Number("Capacity") == 1234.56, "formatted Lenovo numbers");
Check(BatteryHealthAnalyzer.Analyze(new() { DesignWh = 50, FullWh = 40 }).Classification == "GOOD", "health boundary at 80 percent");
Check(BatteryHealthAnalyzer.Analyze(new() { DesignWh = 50, FullWh = 30 }).Classification == "DEGRADED", "health boundary at 60 percent");
Check(BatteryHealthAnalyzer.Analyze(new() { DesignWh = 50, FullWh = 29 }).Classification == "WORN", "health below 60 percent");
Check(BatteryHealthAnalyzer.Analyze(new() { DesignWh = 50, FullWh = 40, RemainingWh = 20, RemainingPercent = 35 }).Inconsistent,
    "15-point gauge disagreement is uncertain");
Check(BatteryHealthAnalyzer.Analyze(new() { DesignWh = double.NaN, FullWh = 40 }).CapacityPercent is null,
    "nonfinite capacities do not produce health");
Check(BatteryHealthAnalyzer.Analyze(new() { DesignWh = 40, FullWh = 50 }).WearPercent == 0, "above-design capacity does not produce negative wear");
Check(Collect(Fixtures()).Batteries.Count == 0, "unavailable providers produce no sample batteries");
data = Fixtures();
data.Set("Lenovo_Battery", Row(("FullChargeCapacity", "36.94 Wh")));
data.Set("Lenovo_Odometer", Row(("Battery_cycles", 418)));
snapshot = Collect(data);
Check(!snapshot.WindowsAvailable && snapshot.LenovoAvailable && snapshot.Batteries.Single().CycleCount == 418,
    "Lenovo-only fallback with single-pack odometer");
using var cancellation = new CancellationTokenSource();
cancellation.Cancel();
try { new BatteryCollector(data).Collect(cancellation.Token); throw new Exception("Cancellation was ignored"); }
catch (OperationCanceledException) { Check(true, "cancelled collection does not query providers"); }
var idle = new BatteryData { ChargingStateKnown = true, TemperatureFromWindows = true, TemperatureC = 50 };
var assessment = ChargingStateAnalyzer.Analyze(idle, true);
Check(assessment.Status == "Idle" && assessment.Advisory!.Contains("may be temporarily suspended"), "elevated temperature warns without diagnosing thermal protection");
Check(ChargingStateAnalyzer.Analyze(idle with { TemperatureC = 34 }, true).Status == "Idle", "ordinary idle is not a charging pause");
Check(!ChargingStateAnalyzer.Analyze(idle, false).Advisory!.Contains("may be temporarily suspended"), "unplugged battery does not get a charging-pause suggestion");
Check(ChargingStateAnalyzer.Analyze(idle with { Charging = true }, true).Status == "Charging", "active charging overrides elevated temperature");
Check(ChargingStateAnalyzer.Analyze(idle with { ChargingStateKnown = false }, true).Status == "Charging state unavailable", "missing charging flags do not imply idle");
var thermal = idle with { LenovoIdentityVerified = true, LenovoStatus = "Charging paused / thermal protection" };
Check(ChargingStateAnalyzer.Analyze(thermal, true).Status.Contains("thermal protection (Lenovo cached report)"), "explicit identity-matched thermal report is qualified as cached");
Check(ChargingStateAnalyzer.Analyze(thermal with { StaleLenovoSnapshot = true }, true).Status == "Idle", "replaced battery cannot provide a pause reason");
Check(ChargingStateAnalyzer.Analyze(thermal with { LenovoIdentityVerified = false }, true).Status == "Idle", "unverified single-pack cache cannot provide a pause reason");
Check(ChargingStateAnalyzer.Analyze(thermal with { Discharging = true }, true).Status == "Discharging", "live discharge overrides cached thermal report");
Check(ChargingStateAnalyzer.Analyze(thermal with { LenovoStatus = "No thermal protection active" }, true).Status == "Idle", "negated thermal text is not misclassified");
Check(ChargingStateAnalyzer.Analyze(thermal with { LenovoStatus = "Charging paused / conservation mode" }, true).Status.Contains("conservation mode"), "explicit conservation reason remains distinct from temperature");
Check(ChargingStateAnalyzer.Analyze(idle with { TemperatureFromWindows = false }, true).Advisory!.StartsWith("Cached Lenovo"), "cached temperature is not presented as a current reading");
Check(ChargingStateAnalyzer.Analyze(idle with { TemperatureC = double.NaN }, true).Advisory!.StartsWith("AC connected"), "invalid temperature cannot trigger elevated advisory");
data = Fixtures();
data.Set("BatteryStaticData", Row(("InstanceName", "a"), ("SerialNumber", "current")));
data.Set("BatteryStatus", Row(("InstanceName", "a")));
data.Set("Lenovo_Battery", Row(("SerialNumber", "current"), ("Status", "NoActivity"), ("Condition", "Normal"), ("Temperature", "50℃")));
battery = Collect(data).Batteries.Single();
Check(!battery.ChargingStateKnown && battery.Status is null && battery.LenovoStatus == "NoActivity" && battery.LenovoCondition == "Normal" && !battery.TemperatureFromWindows,
    "collector preserves cached status and missing live flags separately");
data.Set("BatteryStatus", Row(("InstanceName", "a"), ("Charging", false), ("Discharging", false), ("PowerOnline", true)));
data.Set("BatteryTemperature", Row(("InstanceName", "a"), ("Temperature", 3231.5)));
battery = Collect(data).Batteries.Single();
Check(battery.ChargingStateKnown && battery.PowerOnline == true && battery.TemperatureFromWindows && battery.LenovoIdentityVerified,
    "collector records per-pack AC, live temperature, and verified cache provenance");

string storageDirectory = Path.Combine(Path.GetTempPath(), "PSUM-storage-" + Guid.NewGuid().ToString("N"));
try
{
    var store = new LocalBatteryStore(storageDirectory);
    Check(store.LoadSettings() == new MonitoringSettings(30, true), "new profile uses monitoring defaults");
    store.SaveSettings(new(60, false));
    Check(store.LoadSettings() == new MonitoringSettings(60, false), "settings survive reopening storage");
    store.SaveSettings(new(2, true));
    Check(store.LoadSettings().RefreshSeconds == 30, "unsupported interval is normalized");
    File.WriteAllText(Path.Combine(storageDirectory, "settings.json"), "{invalid");
    try { store.LoadSettings(); throw new Exception("Malformed settings were accepted"); }
    catch (System.Text.Json.JsonException) { Check(true, "malformed settings are reported for UI fallback"); }
    store.SaveSettings(new());
    var privateBattery = new BatteryData
    {
        Serial = "SECRET", Barcode = "SECRET", Fru = "SECRET", Manufacturer = "SECRET",
        LenovoHealth = "SECRET", Status = "SECRET", Source = "SECRET", TemperatureC = double.NaN,
        RemainingPercent = 42, FullWh = 40, DesignWh = 50, PowerW = -10
    };
    var historySnapshot = new BatterySnapshot([privateBattery], true, false, DateTimeOffset.UtcNow, "SECRET", ["SECRET"]);
    await store.AppendAsync(historySnapshot);
    string path = Path.Combine(storageDirectory, "history.jsonl");
    string json = File.ReadAllText(path);
    Check(!json.Contains("SECRET") && !json.Contains("serial") && !json.Contains("manufacturer"), "history excludes identifiers and arbitrary provider text");
    using (var doc = System.Text.Json.JsonDocument.Parse(json))
        Check(doc.RootElement.GetProperty("power_w").GetDouble() == -10 &&
            doc.RootElement.GetProperty("temperature_c").ValueKind == System.Text.Json.JsonValueKind.Null &&
            doc.RootElement.GetProperty("state").GetString() == "unknown",
            "history preserves signed power and safely handles nonfinite values");
    await store.AppendAsync(historySnapshot with
    {
        Batteries = [privateBattery with { ChargingStateKnown = true }]
    });
    using (var idleRecord = System.Text.Json.JsonDocument.Parse(File.ReadLines(path).Last()))
        Check(idleRecord.RootElement.GetProperty("state").GetString() == "idle", "history distinguishes known idle from unknown state");
    await store.AppendAsync(historySnapshot with
    {
        Batteries = [privateBattery with { ChargingStateKnown = true, Charging = true, Discharging = true }]
    });
    using (var inconsistentRecord = System.Text.Json.JsonDocument.Parse(File.ReadLines(path).Last()))
        Check(inconsistentRecord.RootElement.GetProperty("state").GetString() == "inconsistent", "history preserves contradictory charging flags");
    await Task.WhenAll(Enumerable.Range(0, 5).Select(_ => store.AppendAsync(historySnapshot)));
    Check(File.ReadLines(path).Count() == 8, "concurrent appends retain complete records");
    File.AppendAllText(path, "{interrupted");
    await store.AppendAsync(historySnapshot);
    using (var last = System.Text.Json.JsonDocument.Parse(File.ReadLines(path).Last()))
        Check(last.RootElement.GetProperty("remaining_percent").GetInt32() == 42, "partial final record does not corrupt the next observation");
    using (var file = File.OpenWrite(path)) file.SetLength(5 * 1024 * 1024);
    await store.AppendAsync(historySnapshot);
    Check(File.Exists(Path.Combine(storageDirectory, "history.previous.jsonl")) && new FileInfo(path).Length < 5000,
        "history rotates at size limit");
    long length = new FileInfo(path).Length;
    await store.AppendAsync(historySnapshot with { Batteries = [] });
    Check(new FileInfo(path).Length == length, "empty refresh does not create history records");
}
finally { if (Directory.Exists(storageDirectory)) Directory.Delete(storageDirectory, true); }
Console.WriteLine($"{checks} regression checks passed.");

sealed class Fixture : IWmiQuery
{
    private readonly Dictionary<string, WmiRow[]> rows = new();
    public void Set(string name, params WmiRow[] values) => rows[name] = values;
    public WmiQueryResult Query(string nameSpace, string className) => new(rows.GetValueOrDefault(className) ?? []);
}
