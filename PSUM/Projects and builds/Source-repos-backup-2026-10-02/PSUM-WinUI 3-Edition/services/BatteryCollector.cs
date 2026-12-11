using PSUM_WinUI_3_Edition.Models;

namespace PSUM_WinUI_3_Edition.Services;

/// <summary>Collects live Windows measurements and supplements identity-safe Lenovo metadata.</summary>
public sealed class BatteryCollector(IWmiQuery query)
{
    public BatteryCollector() : this(new WindowsWmiQuery()) { }

    // Cancellation prevents subsequent queries; it cannot interrupt an in-flight COM call.
    public Task<BatterySnapshot> CollectAsync(CancellationToken cancellationToken = default) =>
        Task.Run(() => Collect(cancellationToken), cancellationToken);

    /// <summary>Refreshes volatile Windows values without requerying Lenovo's scheduled snapshot.</summary>
    public Task<BatterySnapshot> CollectLiveAsync(BatterySnapshot previous) => Task.Run(() =>
    {
        var diagnostics = new List<string>();
        var status = query.Query(@"ROOT\WMI", "BatteryStatus");
        var basic = query.Query(@"ROOT\CIMV2", "Win32_Battery");
        var temperatures = query.Query(@"ROOT\WMI", "BatteryTemperature");
        if (status.Error is not null) diagnostics.Add(status.Error);
        if (basic.Error is not null) diagnostics.Add(basic.Error);
        if (temperatures.Error is not null) diagnostics.Add(temperatures.Error);
        var packs = previous.Batteries.Select(b => b with { }).ToList();
        foreach (var pack in packs)
        {
            if (pack.TemperatureFromWindows) pack.TemperatureC = null;
            pack.TemperatureFromWindows = false;
        }
        int matchedStatusRows = 0;
        foreach (var row in status.Rows)
        {
            var pack = MatchPack(packs, status.Rows, row, row.Text("InstanceName"), row.Integer("Tag", "BatteryTag"));
            if (pack is null) continue;
            matchedStatusRows++;
            bool? charging = row.OptionalBoolean("Charging"), discharging = row.OptionalBoolean("Discharging");
            pack.Charging = charging == true;
            pack.Discharging = discharging == true;
            pack.ChargingStateKnown = charging.HasValue && discharging.HasValue;
            pack.PowerOnline = row.OptionalBoolean("PowerOnline");
            pack.RemainingWh = pack.RelativeUnits ? null : Unsigned(row, "RemainingCapacity") / 1000;
            pack.VoltageV = Unsigned(row, "Voltage") / 1000 ?? pack.VoltageV;
            double? rate = row.Number("Rate");
            pack.PowerW = pack.RelativeUnits || rate is 2147483648 or -2147483648 or 4294967295 ? null : rate / 1000;
            if (pack.Discharging && pack.PowerW > 0) pack.PowerW = -pack.PowerW;
            pack.Status = pack.Charging ? "Charging" : pack.Discharging ? "Discharging" : pack.ChargingStateKnown ? "Idle" : null;
        }
        foreach (var row in temperatures.Rows)
        {
            var pack = MatchPack(packs, temperatures.Rows, row, row.Text("InstanceName"), row.Integer("Tag", "BatteryTag"));
            if (pack is null) continue;
            double? kelvinTenths = Unsigned(row, "Temperature");
            if (kelvinTenths > 0)
            {
                pack.TemperatureC = kelvinTenths / 10 - 273.15;
                pack.TemperatureFromWindows = true;
            }
        }
        if (packs.Count == 1 && basic.Rows.Count == 1)
            packs[0].RemainingPercent = Percent(basic.Rows[0], "EstimatedChargeRemaining");
        else if (packs.Count > 1)
            foreach (var row in basic.Rows)
            {
                string? device = row.Text("DeviceID", "PNPDeviceID");
                if (device is null) continue;
                var matches = packs.Where(p => string.Equals(p.InstanceName, device, StringComparison.OrdinalIgnoreCase)).ToArray();
                if (matches.Length == 1 && basic.Rows.Count(r => string.Equals(r.Text("DeviceID", "PNPDeviceID"), device, StringComparison.OrdinalIgnoreCase)) == 1)
                    matches[0].RemainingPercent = Percent(row, "EstimatedChargeRemaining");
            }
        bool hasLiveData = status.Rows.Count > 0 || basic.Rows.Count > 0;
        bool stalePacks = packs.Count > 0 && status.Rows.Count > 0 && matchedStatusRows == 0;
        return previous with
        {
            Batteries = packs.AsReadOnly(), CollectedAt = DateTimeOffset.UtcNow,
            WindowsAvailable = hasLiveData,
            Warning = !hasLiveData ? "Live Windows telemetry is unavailable; displayed pack readings are from the last successful refresh."
                : stalePacks ? "Live Windows rows could not be matched to a battery pack; pack readings are from the last successful refresh."
                : previous.Warning,
            Diagnostics = diagnostics.AsReadOnly(), SystemPower = SystemPowerReader.Read()
        };
    });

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
        var staticRows = read(@"ROOT\WMI", "BatteryStaticData").Take(8).ToArray();
        var groups = new Dictionary<string, IReadOnlyList<WmiRow>>
        {
            ["BatteryStaticData"] = staticRows,
            ["BatteryFullChargedCapacity"] = read(@"ROOT\WMI", "BatteryFullChargedCapacity"),
            ["BatteryStatus"] = read(@"ROOT\WMI", "BatteryStatus"),
            ["BatteryCycleCount"] = read(@"ROOT\WMI", "BatteryCycleCount"),
            ["BatteryTemperature"] = read(@"ROOT\WMI", "BatteryTemperature")
        };
        foreach (var row in staticRows)
            packs.Add(new BatteryData { Id = row.Integer("Tag", "BatteryTag"), InstanceName = row.Text("InstanceName"), Source = "Windows WMI" });
        foreach (var (name, rows) in groups)
        foreach (var row in rows)
        {
            string? instance = row.Text("InstanceName");
            int? id = row.Integer("Tag", "BatteryTag");
            BatteryData? pack = MatchPack(packs, rows, row, instance, id);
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
            InstanceName = row.Text("DeviceID", "PNPDeviceID"),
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

    private static BatteryData? MatchPack(List<BatteryData> packs, IReadOnlyList<WmiRow> rows,
        WmiRow row, string? instance, int? tag)
    {
        if (instance is not null)
        {
            var byInstance = packs.Where(p => string.Equals(p.InstanceName, instance, StringComparison.OrdinalIgnoreCase)).ToArray();
            if (byInstance.Length == 1) return byInstance[0];
            // A different named device must never inherit this row through a shared tag.
            if (byInstance.Length > 1 || packs.Any(p => p.InstanceName is not null)) return null;
        }
        if (tag is int id)
        {
            var byTag = packs.Where(p => p.Id == id).ToArray();
            var rowsWithTag = rows.Count(r => r.Integer("Tag", "BatteryTag") == id);
            if (byTag.Length == 1 && rowsWithTag == 1) return byTag[0];
        }
        if (packs.Count == 1 && rows.Count == 1 &&
            (instance is null || packs[0].InstanceName is null || string.Equals(instance, packs[0].InstanceName, StringComparison.OrdinalIgnoreCase)) &&
            (!tag.HasValue || !packs[0].Id.HasValue || tag == packs[0].Id)) return packs[0];
        return null;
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

