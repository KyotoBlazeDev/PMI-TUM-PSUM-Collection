using PSUM_CSharp_Edition.Models;
using PSUM_CSharp_Edition.Services;

namespace PSUM_CSharp_Edition;

public partial class Form1 : Form
{
    private readonly BatteryCollector collector;
    private readonly CancellationTokenSource lifetime = new();
    private BatterySnapshot? snapshot;
    private bool refreshing;
    private LocalBatteryStore store = new();
    private MonitoringSettings settings = new();
    private System.Windows.Forms.Timer? monitorTimer;
    private bool loadingSettings;
    private DateTimeOffset nextRefresh;
    private string? settingsError;
    private string? historyError;

    public Form1()
    {
        InitializeComponent();
        collector = new BatteryCollector();
        Disposed += Form1_Disposed;
    }

    public Form1(BatteryCollector collector, string? dataDirectory = null) : this()
    {
        this.collector = collector;
        store = new LocalBatteryStore(dataDirectory);
    }

    private void Form1_Disposed(object? sender, EventArgs e)
    {
        monitorTimer?.Dispose();
        lifetime.Cancel();
    }
    private void BatterySelector_SelectedIndexChanged(object? sender, EventArgs e) => DisplayBattery();
    private void ShowIdentifiers_CheckedChanged(object? sender, EventArgs e) => DisplayBattery();

    private async void Form1_Shown(object? sender, EventArgs e)
    {
        if (DesignMode || System.ComponentModel.LicenseManager.UsageMode == System.ComponentModel.LicenseUsageMode.Designtime) return;
        loadingSettings = true;
        try { settings = store.LoadSettings(); }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or System.Text.Json.JsonException)
        { settingsError = "Settings could not be loaded; defaults are active."; }
        refreshInterval.SelectedIndex = Array.IndexOf(MonitoringSettings.Intervals, settings.RefreshSeconds);
        recordHistory.Checked = settings.RecordHistory;
        loadingSettings = false;
        monitorTimer = new System.Windows.Forms.Timer { Interval = 1000 };
        monitorTimer.Tick += MonitorTimer_Tick;
        monitorTimer.Start();
        await RefreshBatteryAsync();
    }

    private async void MonitorTimer_Tick(object? sender, EventArgs e)
    {
        UpdateRefreshStatus();
        if (!refreshing && settings.RefreshSeconds > 0 && DateTimeOffset.UtcNow >= nextRefresh)
            await RefreshBatteryAsync();
    }

    private void MonitoringSettings_Changed(object? sender, EventArgs e)
    {
        if (loadingSettings || refreshInterval.SelectedIndex < 0 || monitorTimer is null) return;
        settings = new(MonitoringSettings.Intervals[refreshInterval.SelectedIndex], recordHistory.Checked);
        nextRefresh = DateTimeOffset.UtcNow.AddSeconds(settings.RefreshSeconds);
        try { store.SaveSettings(settings); settingsError = null; }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        { settingsError = "Settings could not be saved; changes apply to this session."; }
        UpdateRefreshStatus();
    }

    private void HistoryFolderButton_Click(object? sender, EventArgs e)
    {
        try
        {
            Directory.CreateDirectory(store.DirectoryPath);
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(store.DirectoryPath) { UseShellExecute = true });
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception)
        { historyError = "History folder could not be opened."; UpdateRefreshStatus(); }
    }

    private void UpdateRefreshStatus()
    {
        string age = snapshot is null ? "Not yet refreshed" : $"Last refreshed: {snapshot.CollectedAt.ToLocalTime():g}";
        if (snapshot is not null && (DateTimeOffset.UtcNow - snapshot.CollectedAt).TotalSeconds > Math.Max(60, settings.RefreshSeconds * 2))
            age += " • Readings are stale";
        updatedLabel.Text = age + (refreshing ? " • Refreshing…" : settings.RefreshSeconds == 0 ? " • Manual refresh (F5)" : $" • Auto-refresh: {settings.RefreshSeconds}s")
            + (settings.RecordHistory ? " • History on" : " • History off")
            + (settingsError is null ? "" : " • " + settingsError)
            + (historyError is null ? "" : " • " + historyError);
    }
    private async void RefreshButton_Click(object? sender, EventArgs e) => await RefreshBatteryAsync();

    protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
    {
        if (keyData == Keys.F5)
        {
            _ = RefreshBatteryAsync();
            return true;
        }
        return base.ProcessCmdKey(ref msg, keyData);
    }

    private async Task RefreshBatteryAsync()
    {
        if (System.ComponentModel.LicenseManager.UsageMode == System.ComponentModel.LicenseUsageMode.Designtime ||
            DesignMode || refreshing || IsDisposed || lifetime.IsCancellationRequested) return;
        refreshing = true;
        refreshButton.Enabled = false;
        messageLabel.Text = snapshot is null ? "Loading battery readings…" : "Refreshing… Previous readings remain visible.";
        try
        {
            var next = await collector.CollectAsync(lifetime.Token);
            if (IsDisposed || lifetime.IsCancellationRequested) return;
            var previous = SelectedBattery;
            snapshot = next;
            batterySelector.Items.Clear();
            for (int i = 0; i < next.Batteries.Count; i++) batterySelector.Items.Add($"Battery {i + 1}");
            batterySelector.Enabled = next.Batteries.Count > 0;
            int selected = previous is null ? -1 : next.Batteries.ToList().FindIndex(b =>
                previous.InstanceName is not null && b.InstanceName == previous.InstanceName ||
                previous.Serial is not null && b.Serial == previous.Serial);
            if (next.Batteries.Count > 0) batterySelector.SelectedIndex = Math.Max(0, selected);
            DisplayBattery();
            messageLabel.Text = next.Warning + (next.Diagnostics.Count > 0
                ? $" {next.Diagnostics.Count} provider queries were unavailable; details are listed below." : "");
            if (settings.RecordHistory)
            {
                try { await store.AppendAsync(next, lifetime.Token); historyError = null; }
                catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
                { historyError = "History could not be saved; battery readings are still available."; }
            }
        }
        catch (OperationCanceledException) when (lifetime.IsCancellationRequested) { }
        catch (Exception)
        {
            if (!IsDisposed && !lifetime.IsCancellationRequested)
                messageLabel.Text = "Battery refresh failed. " + (snapshot is null ? "No readings are available." : "Previous readings remain visible.") + " Try Refresh again.";
        }
        finally
        {
            refreshing = false;
            if (!IsDisposed && !lifetime.IsCancellationRequested)
            {
                refreshButton.Enabled = true;
                nextRefresh = DateTimeOffset.UtcNow.AddSeconds(settings.RefreshSeconds);
                UpdateRefreshStatus();
            }
        }
    }

    private BatteryData? SelectedBattery => snapshot is not null && batterySelector.SelectedIndex >= 0 &&
        batterySelector.SelectedIndex < snapshot.Batteries.Count ? snapshot.Batteries[batterySelector.SelectedIndex] : null;

    private void DisplayBattery()
    {
        detailsGrid.Rows.Clear();
        var battery = SelectedBattery;
        var charging = battery is null ? null : ChargingStateAnalyzer.Analyze(battery,
            snapshot?.Batteries.Count == 1 ? snapshot.SystemPower?.AcOnline : null);
        chargeBar.Value = Math.Clamp(battery?.RemainingPercent ?? 0, 0, 100);
        chargeBar.Visible = battery?.RemainingPercent is not null;
        chargeLabel.Text = battery is null ? "No battery readings available" :
            $"Battery {batterySelector.SelectedIndex + 1} • {charging!.Status} • " +
            (battery.RemainingPercent is int percent ? $"{percent}% remaining" : "Charge unavailable");
        void Row(string property, string? value) => detailsGrid.Rows.Add(property, TextOrUnavailable(value));
        if (battery is not null)
        {
            var health = BatteryHealthAnalyzer.Analyze(battery);
            Row("Status", charging!.Status);
            if (charging.Advisory is not null) Row("Charging advisory", charging.Advisory);
            Row("Charge remaining", Format(battery.RemainingPercent, "%", "0"));
            Row("Remaining capacity", Format(battery.RemainingWh, " Wh"));
            Row("Full-charge capacity", Format(battery.FullWh, " Wh"));
            Row("Design capacity", Format(battery.DesignWh, " Wh"));
            Row("Capacity health", health.Classification + (health.CapacityPercent.HasValue ? $" ({health.CapacityPercent:0.0}%)" : ""));
            Row("Wear", Format(health.WearPercent, "%", "0.0"));
            Row("Voltage", Format(battery.VoltageV, " V"));
            Row("Power (negative = discharging)", Format(battery.PowerW, " W"));
            Row("Temperature", Format(battery.TemperatureC, " °C", "0.0"));
            Row("Temperature source", battery.TemperatureC is null ? null : battery.TemperatureFromWindows ? "Windows (live)" : "Lenovo (cached)");
            Row("Lenovo charging status (cached)", battery.LenovoStatus);
            Row("Lenovo condition (cached)", battery.LenovoCondition);
            Row("Charge cycles", Format(battery.CycleCount, "", "0"));
            Row("Cycle source", battery.CycleCount is null ? null : battery.CycleFromWindows ? "Windows (live)" : "Lenovo (cached)");
            Row("Manufacturer", battery.Manufacturer);
            Row("Chemistry", battery.Chemistry);
            Row("FRU part number", battery.Fru);
            Row("Cached FRU (unverified)", battery.CachedLenovoFru);
            Row("Serial number", Identifier(battery.Serial));
            Row("Lenovo serial (cached)", Identifier(battery.LenovoSerial));
            Row("Barcode", Identifier(battery.Barcode));
            Row("Firmware", battery.Firmware);
            Row("Lenovo health (cached)", battery.LenovoHealth);
            Row("Data source", battery.Source);
            if (battery.RelativeUnits) Row("Capacity units", "Relative units; Wh and capacity health are unavailable.");
            if (health.Inconsistent) Row("Reading quality", "Charge gauge and energy readings disagree; calculated health is hidden.");
        }
        if (snapshot?.SystemPower is { } system)
        {
            Row("AC power (system)", system.AcOnline switch { true => "Connected", false => "Disconnected", _ => null });
            Row("Charge remaining (system)", Format(system.RemainingPercent, "%", "0"));
            Row("Estimated runtime (system)", system.RemainingSeconds is int seconds ? $"{seconds / 60} minutes" : null);
        }
        if (snapshot is not null)
            foreach (var diagnostic in snapshot.Diagnostics) Row("Provider diagnostic", diagnostic);
    }

    private string? Identifier(string? value) => string.IsNullOrWhiteSpace(value) ? null : showIdentifiers.Checked ? value : "Hidden";
    private static string TextOrUnavailable(string? value) => string.IsNullOrWhiteSpace(value) ? "Unavailable" : value;
    private static string? Format(double? value, string unit, string format = "0.00") => value.HasValue ? value.Value.ToString(format) + unit : null;
}
