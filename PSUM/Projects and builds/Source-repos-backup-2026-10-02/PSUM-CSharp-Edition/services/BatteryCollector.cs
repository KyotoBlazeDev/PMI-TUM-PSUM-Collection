using PSUM_CSharp_Edition.Models;

namespace PSUM_CSharp_Edition.Services;

/// <summary>Collects live Windows measurements and supplements identity-safe Lenovo metadata.</summary>
public sealed class BatteryCollector(IWmiQuery query)
{
    public BatteryCollector() : this(new WindowsWmiQuery()) { }

    // Cancellation prevents subsequent queries; it cannot interrupt an in-flight COM call.
    public Task<BatterySnapshot> CollectAsync(CancellationToken cancellationToken = default) =>
        Task.Run(() => Collect(cancellationToken), cancellationToken);

    public BatterySnapshot Collect(CancellationToken cancellationToken = default)
    {
        var diagnostics = new List<string>();
        IReadOnlyList<WmiRow> Read(string ns, string name)
        {
            cancellationToken.ThrowIfCancellationRequested();
            var result = query.Query(ns, name);
            if (result.Error is not null) diagnostics.Add(result.Error);
            return result.Rows;
        }

        var windows = CollectWindows(Read);
        var lenovo = CollectLenovo(Read);
        bool windowsAvailable = windows.Count > 0, lenovoAvailable = lenovo.Count > 0;
        var batteries = Supplement(windows, lenovo);
        string warning = batteries.Count == 0 ? "Battery telemetry is unavailable. No sample values are shown."
            : batteries.Any(b => b.StaleLenovoSnapshot) ? "Battery replacement detected: stale Lenovo identity, health and cycle data were ignored."
            : !lenovoAvailable ? "Showing live Windows battery data. Lenovo WMI is unavailable."
            : !windowsAvailable ? "Live Windows battery data is unavailable; showing the Lenovo snapshot."
            : "Live Windows readings with Lenovo data from Vantage's scheduled snapshot.";
        return new(batteries.AsReadOnly(), windowsAvailable, lenovoAvailable, DateTimeOffset.UtcNow,
            warning, diagnostics.AsReadOnly(), SystemPowerReader.Read());
    }

    private static List<BatteryData> CollectWindows(Func<string, string, IReadOnlyList<WmiRow>> read)
    {
        var packs = new List<BatteryData>();
        string[] classes = ["BatteryStaticData", "BatteryFullChargedCapacity", "BatteryStatus", "BatteryCycleCount", "BatteryTemperature"];
        foreach (string name in classes)
        foreach (var row in read(@"ROOT\WMI", name))
        {
            string? instance = row.Text("InstanceName");
            int? id = row.Integer("Tag", "BatteryTag");
            var matches = packs.Where(b => instance is not null
                ? string.Equals(b.InstanceName, instance, StringComparison.OrdinalIgnoreCase)
                : id.HasValue && b.Id == id).ToArray();
            BatteryData? pack = matches.Length == 1 ? matches[0] : null;
            if (pack is null && name == "BatteryStaticData" && matches.Length == 0 && packs.Count < 8)
            {
                pack = new() { Id = id, InstanceName = instance, Source = "Windows WMI" };
                packs.Add(pack);
            }
            if (pack is null) continue;
            switch (name)
            {
                case "BatteryStaticData":
                    pack.RelativeUnits = row.Number("Capabilities") is double caps && caps >= 0 && caps <= uint.MaxValue && ((uint)caps & 0x40000000) != 0;
                    pack.DesignWh = pack.RelativeUnits ? null : Unsigned(row, "DesignedCapacity") / 1000;
                    pack.VoltageV = Unsigned(row, "DesignedVoltage") / 1000;
                    pack.Manufacturer = row.Text("ManufactureName");
                    pack.Serial = pack.WindowsSerial = row.Text("SerialNumber");
                    pack.Chemistry = BatteryChemistry.Decode(row.Text("Chemistry"));
                    break;
                case "BatteryFullChargedCapacity":
                    pack.FullWh = pack.RelativeUnits ? null : Unsigned(row, "FullChargedCapacity", "FullChargeCapacity") / 1000;
                    break;
                case "BatteryStatus":
                    bool? charging = row.OptionalBoolean("Charging"), discharging = row.OptionalBoolean("Discharging");
                    pack.Charging = charging == true; pack.Discharging = discharging == true;
                    pack.ChargingStateKnown = charging.HasValue && discharging.HasValue;
                    pack.PowerOnline = row.OptionalBoolean("PowerOnline");
                    pack.RemainingWh = pack.RelativeUnits ? null : Unsigned(row, "RemainingCapacity") / 1000;
                    pack.VoltageV = Unsigned(row, "Voltage") / 1000 ?? pack.VoltageV;
                    double? rate = row.Number("Rate");
                    pack.PowerW = pack.RelativeUnits || rate is 2147483648 or -2147483648 or 4294967295 ? null : rate / 1000;
                    if (pack.Discharging && pack.PowerW > 0) pack.PowerW = -pack.PowerW;
                    pack.Status = pack.Charging ? "Charging" : pack.Discharging ? "Discharging" : pack.ChargingStateKnown ? "Idle" : null;
                    break;
                case "BatteryCycleCount":
                    pack.CycleCount = row.Integer("CycleCount"); pack.CycleFromWindows = pack.CycleCount.HasValue;
                    break;
                case "BatteryTemperature":
                    double? temperature = Unsigned(row, "Temperature");
                    pack.TemperatureC = temperature > 0 ? temperature / 10 - 273.15 : null;
                    pack.TemperatureFromWindows = pack.TemperatureC.HasValue;
                    break;
            }
        }
        var basic = read(@"ROOT\CIMV2", "Win32_Battery").Take(8).Select(row => new BatteryData
        {
            RemainingPercent = Percent(row, "EstimatedChargeRemaining"),
            Chemistry = BatteryChemistry.Decode(row.Text("Chemistry"), true),
            Status = row.Text("Status"), Source = "Windows WMI"
        }).ToList();
        if (packs.Count == 0) return basic;
        if (packs.Count == 1 && basic.Count == 1)
        {
            packs[0].RemainingPercent = basic[0].RemainingPercent;
            packs[0].Chemistry ??= basic[0].Chemistry;
        }
        return packs;
    }

    private static List<BatteryData> CollectLenovo(Func<string, string, IReadOnlyList<WmiRow>> read)
    {
        var packs = read(@"ROOT\Lenovo", "Lenovo_Battery").Take(8).Select(row => new BatteryData
        {
            Id = row.Integer("BatteryId", "Tag", "BatteryNumber"),
            RemainingPercent = Percent(row, "RemainingPercentage", "EstimatedChargeRemaining", "ChargeRemaining", "ChargeLevel", "Percent", "BatteryPercent", "CurrentCharge"),
            CycleCount = row.Integer("CycleCount", "Cycles", "BatteryCycleCount", "BatteryCycles", "AccumulatedCycles"),
            DesignWh = Energy(row, "DesignCapacity", "DesignedCapacity"),
            FullWh = Energy(row, "FullChargeCapacity", "FullChargedCapacity", "LastFullCharge"),
            RemainingWh = Energy(row, "RemainingCapacity", "CurrentCapacity", "ChargeRemainingmWh"),
            VoltageV = Scale(row.Number("Voltage"), 100), PowerW = Scale(row.Number("Wattage"), 200),
            TemperatureC = Temperature(row.Number("Temperature", "BatteryTemperature", "TemperatureC")),
            Manufacturer = row.Text("Manufacturer", "ManufactureName", "Make"),
            Fru = row.Text("FRUPartNumber", "FruPartNumber", "FRU", "PartNumber"),
            Serial = row.Text("SerialNumber", "Serial"), LenovoSerial = row.Text("SerialNumber", "Serial"),
            LenovoHealth = row.Text("BatteryHealth", "HealthStatus", "Health"),
            Barcode = row.Text("BarCode"), Chemistry = BatteryChemistry.Decode(row.Text("DeviceChemistry", "Chemistry")),
            Firmware = row.Text("FirmwareVersion"), Status = row.Text("Status"),
            LenovoStatus = row.Text("Status"), LenovoCondition = row.Text("Condition"), Source = "Lenovo WMI"
        }).ToList();
        if (packs.Count > 0)
            foreach (var row in read(@"ROOT\Lenovo", "Lenovo_Odometer"))
                if (packs.Count == 1) packs[0].CycleCount ??= row.Integer("Battery_cycles", "BatteryCycles", "CycleCount");
        return packs;
    }

    private static List<BatteryData> Supplement(List<BatteryData> windows, List<BatteryData> cached)
    {
        if (windows.Count == 0) return cached;
        foreach (var pack in windows)
        {
            bool singleUnknown = windows.Count == 1 && cached.Count == 1 &&
                (pack.WindowsSerial is null || cached[0].Serial is null);
            var matches = cached.Where(b => b.Serial is not null && Same(pack.WindowsSerial, b.Serial)).ToArray();
            var match = singleUnknown ? cached[0] : matches.Length == 1 &&
                windows.Count(b => Same(b.WindowsSerial, pack.WindowsSerial)) == 1 ? matches[0] : null;
            if (match is null)
            {
                if (windows.Count == 1 && cached.Count == 1)
                {
                    pack.StaleLenovoSnapshot = true;
                    pack.Source = "Windows WMI (stale Lenovo snapshot ignored)";
                }
                continue;
            }
            pack.LenovoSerial = match.Serial; pack.LenovoHealth = match.LenovoHealth;
            pack.LenovoStatus = match.LenovoStatus; pack.LenovoCondition = match.LenovoCondition;
            pack.LenovoIdentityVerified = !singleUnknown;
            pack.CycleCount ??= match.CycleCount;
            if (singleUnknown) pack.CachedLenovoFru = match.Fru;
            else pack.Fru ??= match.Fru;
            pack.Barcode ??= match.Barcode; pack.Manufacturer ??= match.Manufacturer;
            pack.TemperatureC ??= match.TemperatureC; pack.Firmware ??= match.Firmware;
            pack.Chemistry ??= match.Chemistry;
            pack.Source = "Lenovo WMI + Windows WMI";
        }
        return windows;
    }

    private static bool Same(string? a, string? b) => a is not null && b is not null && string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
    private static int? Percent(WmiRow row, params string[] names) => row.Integer(names) is int n && n <= 100 ? n : null;
    private static double? Unsigned(WmiRow row, params string[] names) => row.Number(names) is double n && n >= 0 && n < uint.MaxValue ? n : null;
    private static double? Energy(WmiRow row, params string[] names) => Scale(Unsigned(row, names), 200);
    private static double? Scale(double? n, double threshold) => Math.Abs(n ?? 0) > threshold ? n / 1000 : n;
    private static double? Temperature(double? n) => n > 200 ? n / 10 - 273.15 : n;
}
