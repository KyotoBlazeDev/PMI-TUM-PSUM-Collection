using System.Text.Json;
using PSUM_WinUI_3_Edition.Models;

namespace PSUM_WinUI_3_Edition.Services;

public sealed record BatteryAlert(string Key, string Title, string Message, string Action);
public sealed record AlertEvaluation(IReadOnlyList<BatteryAlert> Active, IReadOnlyList<BatteryAlert> New, bool StateChanged);

public sealed class BatteryAlertSettings
{
    public bool WindowsNotificationsEnabled { get; set; } = true;
    public int? LowChargePercent { get; set; } = 20;
    public int? HighTemperatureC { get; set; } = 45;
    public int? HealthDropPoints { get; set; } = 5;
}

public sealed class BatteryAlertMonitor
{
    private sealed class State
    {
        public BatteryAlertSettings Settings { get; set; } = new();
        public bool LowNotified { get; set; }
        public Dictionary<string, DateTimeOffset> HotSince { get; set; } = [];
        public HashSet<string> HotNotified { get; set; } = [];
        public Dictionary<string, double> HealthNotifiedAt { get; set; } = [];
    }

    private readonly string _path;
    private State _state = new();
    public BatteryAlertSettings Settings => _state.Settings;

    public BatteryAlertMonitor(string? path = null) => _path = path ?? Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PSUM", "battery-alerts.json");

    public async Task LoadAsync()
    {
        if (!File.Exists(_path)) return;
        try { _state = JsonSerializer.Deserialize<State>(await File.ReadAllTextAsync(_path)) ?? new(); }
        catch (JsonException) { throw new InvalidDataException("Battery alert settings file is invalid."); }
        _state.Settings ??= new();
        _state.HotSince ??= [];
        _state.HotNotified ??= [];
        _state.HealthNotifiedAt ??= [];
    }

    public async Task SaveAsync()
    {
        Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
        string temp = _path + ".tmp";
        await File.WriteAllTextAsync(temp, JsonSerializer.Serialize(_state));
        File.Move(temp, _path, true);
    }

    public AlertEvaluation Evaluate(BatterySnapshot snapshot,
        IReadOnlyDictionary<string, double> previousHealth, DateTimeOffset now)
    {
        var active = new List<BatteryAlert>();
        var fresh = new List<BatteryAlert>();
        bool changed = false;

        int? lowLimit = Settings.LowChargePercent is >= 1 and <= 50 ? Settings.LowChargePercent : null;
        int? low = snapshot.SystemPower?.RemainingPercent;
        bool lowActive = lowLimit.HasValue && low is >= 0 and <= 100 && low <= lowLimit && snapshot.SystemPower?.AcOnline == false;
        if (lowActive)
        {
            var alert = new BatteryAlert("low", "Low battery", $"Battery is at {low}%. Connect to power soon.", "Open Windows Power & battery");
            active.Add(alert);
            if (!_state.LowNotified) { fresh.Add(alert); _state.LowNotified = true; changed = true; }
        }
        else if (_state.LowNotified && (!lowLimit.HasValue || low > lowLimit + 5))
        {
            _state.LowNotified = false;
            changed = true;
        }

        int? tempLimit = Settings.HighTemperatureC is >= 35 and <= 60 ? Settings.HighTemperatureC : null;
        int? dropLimit = Settings.HealthDropPoints is >= 1 and <= 30 ? Settings.HealthDropPoints : null;
        foreach (var battery in snapshot.Batteries)
        {
            string? key = BatteryHistoryStore.GetPackKey(battery);
            if (key is null || battery.StaleLenovoSnapshot) continue;
            string label = battery.InstanceName ?? battery.Manufacturer ?? "Battery pack";
            bool hot = tempLimit.HasValue && snapshot.WindowsAvailable && battery.TemperatureFromWindows &&
                battery.TemperatureC is double t && double.IsFinite(t) && t >= tempLimit;
            if (hot)
            {
                if (!_state.HotSince.TryGetValue(key, out var since))
                {
                    _state.HotSince[key] = now;
                    changed = true;
                }
                else if (now - since >= TimeSpan.FromMinutes(3))
                {
                    var alert = new BatteryAlert("hot:" + key, "Battery temperature elevated",
                        $"{label} is {battery.TemperatureC:F1}°C after at least 3 minutes of high readings. Let the device cool and reduce demanding tasks.",
                        "Open Windows Power & battery");
                    active.Add(alert);
                    if (_state.HotNotified.Add(key)) { fresh.Add(alert); changed = true; }
                }
            }
            else
            {
                if (_state.HotSince.Remove(key)) changed = true;
                if (battery.TemperatureFromWindows && battery.TemperatureC < tempLimit - 2 && _state.HotNotified.Remove(key)) changed = true;
            }

            var health = BatteryHealthAnalyzer.Analyze(battery);
            if (!dropLimit.HasValue || !previousHealth.TryGetValue(key, out double prior) ||
                health.Inconsistent || health.CapacityPercent is not double current ||
                !double.IsFinite(prior) || !double.IsFinite(current)) continue;
            if (prior - current >= dropLimit)
            {
                var alert = new BatteryAlert("health:" + key, "Battery capacity dropped",
                    $"{label} is at {current:F1}% of design capacity, down from {prior:F1}% at the previous recorded day. Review its history and battery report.",
                    "View history");
                active.Add(alert);
                if (!_state.HealthNotifiedAt.TryGetValue(key, out double last) || current <= last - dropLimit)
                {
                    fresh.Add(alert);
                    _state.HealthNotifiedAt[key] = current;
                    changed = true;
                }
            }
        }
        return new(active, fresh, changed);
    }
}
