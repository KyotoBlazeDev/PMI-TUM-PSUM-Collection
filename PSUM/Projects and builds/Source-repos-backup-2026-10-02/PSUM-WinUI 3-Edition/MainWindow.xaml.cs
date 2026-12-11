using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using PSUM_WinUI_3_Edition.Models;
using PSUM_WinUI_3_Edition.Services;
using System;
using System.Diagnostics;
using Microsoft.Windows.AppNotifications;
using Microsoft.Windows.AppNotifications.Builder;

namespace PSUM_WinUI_3_Edition;

public sealed partial class MainWindow : Window
{
    private readonly BatteryCollector _collector = new();
    private readonly BatteryHistoryStore _history = new();
    private readonly BatteryAlertMonitor _alerts = new();
    private readonly Dictionary<string, double> _previousHealth = [];
    private bool _notificationsReady;
    private bool _notificationsApiReady;
    private string? _notificationError;
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(10) };
    private bool _refreshing;
    private BatterySnapshot? _snapshot;
    private string _fullWarning = "";
    private int _emptyPolls;
    private int _refreshSeconds = 10;

    public MainWindow()
    {
        InitializeComponent();
        Root.Loaded += (_, _) =>
        {
            try { AppWindow.SetIcon(System.IO.Path.Combine(AppContext.BaseDirectory, "Assets", "Battery 2 (Full).ico")); }
            catch (Exception ex) { StatusBar.Message = $"Window icon could not be set: {ex.Message}"; }
        };
        _timer.Tick += async (_, _) => await RefreshAsync(liveOnly: true);
        try
        {
            if (App.NotificationIdentityReady && AppNotificationManager.IsSupported())
            {
                AppNotificationManager.Default.NotificationInvoked += (_, _) => { };
                _notificationsApiReady = true;
            }
        }
        catch (Exception ex) { _notificationsApiReady = false; _notificationError = ex.Message; }
        Closed += (_, _) =>
        {
            if (_notificationsReady)
                try { AppNotificationManager.Default.Unregister(); }
                catch { /* The process is closing; persistent cleanup is an explicit user action. */ }
        };
        _ = StartAsync();
    }

    private async System.Threading.Tasks.Task StartAsync()
    {
        try { await _alerts.LoadAsync(); }
        catch (Exception ex) { StatusBar.Message = $"Alert settings could not be loaded: {ex.Message}"; }
        if (_alerts.Settings.WindowsNotificationsEnabled) RegisterWindowsNotifications();
        await RefreshAsync();
    }

    private void RegisterWindowsNotifications()
    {
        if (_notificationsReady) return;
        if (!_notificationsApiReady)
        {
            _notificationError ??= App.NotificationIdentityReady ? "Windows notification API is unavailable." : "Windows notification identity could not be set.";
            return;
        }
        try
        {
            string icon = System.IO.Path.Combine(AppContext.BaseDirectory, "Assets", "Battery 2 (Full).ico");
            AppNotificationManager.Default.Register("PSUM", new Uri(icon));
            _notificationsReady = true;
            _notificationError = null;
        }
        catch (Exception ex) { _notificationError = ex.Message; }
    }

    private async System.Threading.Tasks.Task RemoveWindowsIntegrationAsync()
    {
        _alerts.Settings.WindowsNotificationsEnabled = false;
        await _alerts.SaveAsync();
        if (App.NotificationIdentityReady && AppNotificationManager.IsSupported())
        {
            await AppNotificationManager.Default.RemoveAllAsync();
            AppNotificationManager.Default.UnregisterAll();
        }
        _notificationsReady = false;
        _notificationError = null;
    }

    private async void RefreshButton_Click(object sender, RoutedEventArgs e) => await RefreshAsync();

    private async System.Threading.Tasks.Task RefreshAsync(bool liveOnly = false)
    {
        if (_refreshing) return;
        _refreshing = true;
        _timer.Stop();
        RefreshButton.IsEnabled = false;
        try
        {
            var next = liveOnly && _snapshot is not null ? await _collector.CollectLiveAsync(_snapshot) : await _collector.CollectAsync();
            if (liveOnly && next.WindowsAvailable && next.Warning == _snapshot?.Warning) next = next with { Warning = _fullWarning };
            if (!liveOnly) _fullWarning = next.Warning;
            _snapshot = next;
            string? historyError = null;
            if (!liveOnly)
                try { await _history.RecordAsync(next); }
                catch (Exception ex) { historyError = ex.Message; }
            if (!liveOnly && historyError is null)
            {
                _previousHealth.Clear();
                try
                {
                    foreach (var battery in next.Batteries)
                    {
                        string? key = BatteryHistoryStore.GetPackKey(battery);
                        if (key is null) continue;
                        var points = await _history.GetAsync(battery);
                        var prior = points.LastOrDefault(p => p.Day.Date < next.CollectedAt.LocalDateTime.Date && p.CapacityPercent.HasValue);
                        if (prior?.CapacityPercent is double value) _previousHealth[key] = value;
                    }
                }
                catch (Exception ex) { _previousHealth.Clear(); historyError = ex.Message; }
            }
            _emptyPolls = liveOnly && !next.WindowsAvailable ? Math.Min(3, _emptyPolls + 1) : 0;
            Render(next);
            if (historyError is not null) StatusBar.Message += $" Battery history could not be saved: {historyError}";
            if (_alerts.Settings.WindowsNotificationsEnabled && _notificationError is not null)
                StatusBar.Message += $" Windows notifications unavailable: {_notificationError}";
            var evaluation = _alerts.Evaluate(next, _previousHealth, next.CollectedAt);
            RenderAlerts(evaluation.Active);
            if (evaluation.StateChanged)
                try { await _alerts.SaveAsync(); }
                catch (Exception ex) { StatusBar.Message += $" Alert state could not be saved: {ex.Message}"; }
            foreach (var alert in evaluation.New)
                if (_notificationsReady)
                    try
                    {
                        var notification = new AppNotificationBuilder().AddText(alert.Title).AddText(alert.Message).BuildNotification();
                        AppNotificationManager.Default.Show(notification);
                    }
                    catch (Exception ex) { StatusBar.Message += $" Windows notification unavailable: {ex.Message}"; _notificationsReady = false; }
        }
        catch (Exception ex)
        {
            StatusBar.Severity = InfoBarSeverity.Error;
            StatusBar.Title = "Battery telemetry could not be read";
            StatusBar.Message = ex.Message;
        }
        finally
        {
            _refreshing = false; RefreshButton.IsEnabled = true;
            _timer.Interval = TimeSpan.FromSeconds(Math.Min(60, _refreshSeconds * (1 << _emptyPolls)));
            _timer.Start();
        }
    }

    private void Render(BatterySnapshot snapshot)
    {
        StatusBar.Severity = snapshot.Batteries.Count == 0 ? InfoBarSeverity.Warning : InfoBarSeverity.Informational;
        StatusBar.Title = snapshot.Batteries.Count == 0 ? "No battery readings" : $"{snapshot.Batteries.Count} battery pack{(snapshot.Batteries.Count == 1 ? "" : "s")} found";
        StatusBar.Message = snapshot.Warning;
        SystemChargeText.Text = Percent(snapshot.SystemPower?.RemainingPercent);
        AcPowerText.Text = snapshot.SystemPower?.AcOnline switch { true => "Connected", false => "Disconnected", _ => "Unavailable" };
        RemainingTimeText.Text = snapshot.SystemPower?.RemainingSeconds is int seconds && seconds > 0
            ? $"{TimeSpan.FromSeconds(seconds):h\\:mm}" : "Unavailable";
        BatteryCards.Children.Clear();
        if (snapshot.Batteries.Count == 0)
            BatteryCards.Children.Add(new TextBlock { Text = "No pack data was returned. Windows and Lenovo telemetry may be unavailable on this device.", TextWrapping = TextWrapping.Wrap });
        foreach (var battery in snapshot.Batteries) BatteryCards.Children.Add(CreateBatteryCard(battery));
        UpdatedText.Text = $"Last refreshed: {snapshot.CollectedAt.ToLocalTime():g}";
        DiagnosticsText.Text = snapshot.Diagnostics.Count == 0 ? "No provider errors reported." : string.Join(Environment.NewLine, snapshot.Diagnostics);
    }

    private void RenderAlerts(IReadOnlyList<BatteryAlert> alerts)
    {
        AlertCards.Children.Clear();
        foreach (var alert in alerts)
        {
            var action = new Button { Content = alert.Action };
            action.Click += async (_, _) =>
            {
                if (alert.Action == "View history") await ShowHistoryAsync();
                else Process.Start(new ProcessStartInfo("ms-settings:powersleep") { UseShellExecute = true });
            };
            AlertCards.Children.Add(new InfoBar { IsOpen = true, Severity = InfoBarSeverity.Warning,
                Title = alert.Title, Message = alert.Message, ActionButton = action });
        }
    }

    private static Border CreateBatteryCard(BatteryData battery)
    {
        var health = BatteryHealthAnalyzer.Analyze(battery);
        var charging = ChargingStateAnalyzer.Analyze(battery, null);
        var content = new StackPanel { Spacing = 12 };
        content.Children.Add(new TextBlock { Text = battery.InstanceName ?? battery.Manufacturer ?? "Battery pack", FontSize = 20, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold });
        content.Children.Add(new TextBlock { Text = $"Source: {battery.Source}" });
        if (!health.Inconsistent && battery.RemainingPercent is >= 0 and <= 100)
            content.Children.Add(new ProgressBar { Minimum = 0, Maximum = 100, Value = battery.RemainingPercent.Value });
        var metrics = new Grid { ColumnSpacing = 20, RowSpacing = 12 };
        for (int i = 0; i < 3; i++) metrics.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        for (int i = 0; i < 2; i++) metrics.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        AddMetric(metrics, 0, 0, "Charge", health.Inconsistent ? "Uncertain" : Percent(battery.RemainingPercent));
        AddMetric(metrics, 1, 0, "Health", health.CapacityPercent is double value ? $"{value:F1}% · {health.Classification}" : health.Classification);
        AddMetric(metrics, 2, 0, "Charging state", charging.Status);
        AddMetric(metrics, 0, 1, "Remaining / full / design", $"{Number(battery.RemainingWh, "Wh")} / {Number(battery.FullWh, "Wh")} / {Number(battery.DesignWh, "Wh")}");
        AddMetric(metrics, 1, 1, "Cycles", battery.CycleCount?.ToString() ?? "Unavailable");
        AddMetric(metrics, 2, 1, "Temperature", Number(battery.TemperatureC, "°C"));
        content.Children.Add(metrics);
        if (health.Inconsistent)
            content.Children.Add(new InfoBar { IsOpen = true, Severity = InfoBarSeverity.Warning,
                Title = "Charge readings disagree",
                Message = $"Reported gauge: {Percent(battery.RemainingPercent)}. Remaining energy: {Number(battery.RemainingWh, "Wh")} of {Number(battery.FullWh, "Wh")} full. Neither reading is assumed correct." });
        if (health.CapacityPercent is double capacity && capacity < 80)
            content.Children.Add(new InfoBar { IsOpen = true, Severity = InfoBarSeverity.Warning,
                Title = "Battery capacity reduced", Message = $"Full charge capacity is {capacity:F1}% of design capacity." });
        content.Children.Add(new TextBlock { Text = $"Power: {Number(battery.PowerW, "W")}  ·  Voltage: {Number(battery.VoltageV, "V")}", TextWrapping = TextWrapping.Wrap });
        content.Children.Add(new TextBlock { Text = $"Manufacturer: {battery.Manufacturer ?? "Unavailable"}  ·  Chemistry: {battery.Chemistry ?? "Unavailable"}", TextWrapping = TextWrapping.Wrap, Opacity = 0.7 });
        if (charging.Advisory is not null)
            content.Children.Add(new InfoBar { IsOpen = true, Severity = InfoBarSeverity.Informational, Message = charging.Advisory });
        if (battery.StaleLenovoSnapshot)
            content.Children.Add(new InfoBar { IsOpen = true, Severity = InfoBarSeverity.Warning, Message = "Lenovo snapshot identity does not match the live battery; cached metadata was ignored." });
        return new Border
        {
            Background = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["CardBackgroundFillColorDefaultBrush"],
            BorderBrush = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["CardStrokeColorDefaultBrush"],
            BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(8), Padding = new Thickness(20), Child = content
        };
    }

    private static void AddMetric(Grid grid, int column, int row, string label, string value)
    {
        var stack = new StackPanel { Spacing = 3 };
        stack.Children.Add(new TextBlock { Text = label, Opacity = 0.7 });
        stack.Children.Add(new TextBlock { Text = value, FontSize = 17, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap });
        Grid.SetColumn(stack, column); Grid.SetRow(stack, row); grid.Children.Add(stack);
    }

    private static string Percent(int? value) => value is >= 0 and <= 100 ? $"{value}%" : "Unavailable";
    private static string Number(double? value, string unit) => value is double n && double.IsFinite(n) ? $"{n:F1} {unit}" : "Unavailable";
}
