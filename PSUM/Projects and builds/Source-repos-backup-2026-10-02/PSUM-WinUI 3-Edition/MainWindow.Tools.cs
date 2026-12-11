using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using PSUM_WinUI_3_Edition.Models;
using PSUM_WinUI_3_Edition.Services;
using System.Diagnostics;
using WinRT.Interop;
using Windows.Storage.Pickers;
using Microsoft.UI.Xaml.Media;
using Windows.UI;
using Line = Microsoft.UI.Xaml.Shapes.Line;
using Ellipse = Microsoft.UI.Xaml.Shapes.Ellipse;

namespace PSUM_WinUI_3_Edition;

public sealed partial class MainWindow
{
    private bool _showIdentifiers;

    private async void HistoryButton_Click(object sender, RoutedEventArgs e) => await ShowHistoryAsync();

    private async Task ShowHistoryAsync()
    {
        var body = new StackPanel { Spacing = 16 };
        if (_snapshot is null || _snapshot.Batteries.Count == 0)
            body.Children.Add(new TextBlock { Text = "No battery packs are available yet." });
        else foreach (var battery in _snapshot.Batteries)
        {
            var section = new StackPanel { Spacing = 8 };
            section.Children.Add(new TextBlock { Text = battery.InstanceName ?? battery.Manufacturer ?? "Battery pack", FontSize = 18, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold });
            try
            {
                var points = await _history.GetAsync(battery);
                if (points.Count == 0)
                    section.Children.Add(new TextBlock { Text = "No history yet. A reading is saved when the app starts or you press Refresh, at most once per day.", TextWrapping = TextWrapping.Wrap });
                else
                {
                    section.Children.Add(new TextBlock { Text = $"{points.Count} daily reading(s), {points[0].Day:d}–{points[^1].Day:d}. Kept for one year.", Opacity = 0.7 });
                    section.Children.Add(new TextBlock { Text = "Full charge capacity as a percentage of design" });
                    section.Children.Add(CapacityChart(points));
                    foreach (var point in points.TakeLast(10).Reverse())
                    {
                        string capacity = point.CapacityPercent is double c ? $"{c:F1}%" : "—";
                        string temperature = point.TemperatureC is double t ? $"{t:F1}°C" : "—";
                        section.Children.Add(new TextBlock { Text = $"{point.Day:d}  ·  Health {capacity}  ·  Cycles {point.Cycles?.ToString() ?? "—"}  ·  Temperature {temperature}", TextWrapping = TextWrapping.Wrap });
                    }
                }
            }
            catch (Exception ex) { section.Children.Add(new TextBlock { Text = $"History could not be read: {ex.Message}", TextWrapping = TextWrapping.Wrap }); }
            body.Children.Add(section);
        }
        await ShowToolDialog("Battery history", body);
    }

    private static Canvas CapacityChart(IReadOnlyList<BatteryHistoryPoint> points)
    {
        const double width = 420, height = 120, inset = 6;
        var chart = new Canvas { Width = width, Height = height };
        var values = points.Where(p => p.CapacityPercent is >= 0 and <= 120).ToArray();
        if (values.Length == 0) return chart;
        double span = Math.Max(1, (values[^1].Day - values[0].Day).TotalDays);
        var stroke = new SolidColorBrush(Color.FromArgb(255, 0, 120, 215));
        double X(BatteryHistoryPoint p) => inset + (p.Day - values[0].Day).TotalDays / span * (width - 2 * inset);
        double Y(BatteryHistoryPoint p) => height - inset - p.CapacityPercent!.Value / 120 * (height - 2 * inset);
        for (int i = 1; i < values.Length; i++)
            chart.Children.Add(new Line { X1 = X(values[i - 1]), Y1 = Y(values[i - 1]), X2 = X(values[i]), Y2 = Y(values[i]), Stroke = stroke, StrokeThickness = 2 });
        foreach (var point in values)
        {
            var dot = new Ellipse { Width = 6, Height = 6, Fill = stroke };
            Canvas.SetLeft(dot, X(point) - 3); Canvas.SetTop(dot, Y(point) - 3);
            chart.Children.Add(dot);
        }
        return chart;
    }

    private async void WarrantyButton_Click(object sender, RoutedEventArgs e)
    {
        var (records, errors) = await new WarrantyReader().ReadAsync();
        var body = new StackPanel { Spacing = 12 };
        if (records.Count == 0)
            body.Children.Add(new TextBlock { Text = "No Lenovo warranty records are currently available. Source checked: ROOT\\Lenovo.", TextWrapping = TextWrapping.Wrap });
        foreach (var (item, index) in records.Select((value, index) => (value, index)))
        {
            string title = item.Source == "Lenovo_WarrantyInformation" ? "Device warranty status" : item.Name ?? item.Element ?? $"Warranty element #{index + 1}";
            var card = new StackPanel { Spacing = 4 };
            card.Children.Add(new TextBlock { Text = title, FontSize = 18, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap });
            AddWarrantyField(card, "Element", item.Element);
            AddWarrantyField(card, "Type", item.Type);
            AddWarrantyField(card, "Description", item.Description);
            var end = WarrantyReader.ParseDate(item.EndDate);
            if (end is DateTime date)
            {
                int days = (date.Date - DateTime.Today).Days;
                AddWarrantyField(card, "Remaining", days > 0 ? $"{days} days (until {date:d})" : days == 0 ? $"Expires today ({date:d})" : $"Expired {-days} days ago ({date:d})");
            }
            AddWarrantyField(card, "Lenovo status", item.Status);
            AddWarrantyField(card, "Start", WarrantyReader.ParseDate(item.StartDate)?.ToString("d") ?? item.StartDate);
            AddWarrantyField(card, "End", end?.ToString("d") ?? item.EndDate);
            AddWarrantyField(card, "Service level", item.ServiceLevel);
            AddWarrantyField(card, "Provider", item.Provider);
            AddWarrantyField(card, "Last update", WarrantyReader.ParseDate(item.LastUpdateTime)?.ToString("d") ?? item.LastUpdateTime);
            AddWarrantyField(card, "Serial", item.SerialNumber is null ? null : _showIdentifiers ? item.SerialNumber : "Hidden in Settings");
            AddWarrantyField(card, "Source", item.Source);
            body.Children.Add(new Border { Padding = new Thickness(12), CornerRadius = new CornerRadius(8), Background = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["CardBackgroundFillColorDefaultBrush"], Child = card });
        }
        if (errors.Count > 0) body.Children.Add(new TextBlock { Text = string.Join(Environment.NewLine, errors), TextWrapping = TextWrapping.Wrap, Opacity = 0.7 });
        await ShowToolDialog("Lenovo warranty", body);
    }

    private static void AddWarrantyField(StackPanel panel, string label, string? value)
    {
        if (!string.IsNullOrWhiteSpace(value)) panel.Children.Add(new TextBlock { Text = $"{label}: {value}", TextWrapping = TextWrapping.Wrap });
    }

    private async void SettingsButton_Click(object sender, RoutedEventArgs e)
    {
        var body = new StackPanel { Spacing = 12 };
        var show = new ToggleSwitch { Header = "Show serial numbers for this session", IsOn = _showIdentifiers };
        show.Toggled += (_, _) => _showIdentifiers = show.IsOn;
        body.Children.Add(show);
        var cadence = new ComboBox { Header = "Automatic refresh", MinWidth = 180 };
        foreach (int seconds in new[] { 10, 30, 60 }) cadence.Items.Add($"{seconds} seconds");
        cadence.SelectedIndex = _refreshSeconds switch { 30 => 1, 60 => 2, _ => 0 };
        cadence.SelectionChanged += (_, _) =>
        {
            _refreshSeconds = cadence.SelectedIndex switch { 1 => 30, 2 => 60, _ => 10 };
            _timer.Interval = TimeSpan.FromSeconds(_refreshSeconds);
        };
        body.Children.Add(cadence);
        body.Children.Add(new TextBlock { Text = "Alerts", Style = (Style)Application.Current.Resources["SubtitleTextBlockStyle"] });
        body.Children.Add(new TextBlock { Text = "Alerts run while PSUM is open. Temperature must stay high for 3 minutes; capacity drops are compared with the previous recorded day.", TextWrapping = TextWrapping.Wrap });
        var low = new ComboBox { Header = "Low charge", MinWidth = 220 };
        foreach (var option in new[] { "Off", "10%", "15%", "20%", "25%", "30%" }) low.Items.Add(option);
        low.SelectedIndex = _alerts.Settings.LowChargePercent switch { 10 => 1, 15 => 2, 20 => 3, 25 => 4, 30 => 5, _ => 0 };
        body.Children.Add(low);
        var temp = new ComboBox { Header = "Sustained temperature", MinWidth = 220 };
        foreach (var option in new[] { "Off", "40°C", "45°C", "50°C" }) temp.Items.Add(option);
        temp.SelectedIndex = _alerts.Settings.HighTemperatureC switch { 40 => 1, 45 => 2, 50 => 3, _ => 0 };
        body.Children.Add(temp);
        var health = new ComboBox { Header = "Capacity drop", MinWidth = 220 };
        foreach (var option in new[] { "Off", "5 percentage points", "10 percentage points", "15 percentage points" }) health.Items.Add(option);
        health.SelectedIndex = _alerts.Settings.HealthDropPoints switch { 5 => 1, 10 => 2, 15 => 3, _ => 0 };
        body.Children.Add(health);
        bool notificationsWereEnabled = _alerts.Settings.WindowsNotificationsEnabled;
        var windowsNotifications = new ToggleSwitch { Header = "Windows notifications", IsOn = notificationsWereEnabled };
        body.Children.Add(windowsNotifications);
        body.Children.Add(new TextBlock { Text = "Turning this off removes PSUM's Windows notification registration and delivered notifications. Dashboard alerts still work while PSUM is open. Windows may retain a notification preferences entry.", TextWrapping = TextWrapping.Wrap });
        bool removeRequested = false;
        var remove = new Button { Content = "Remove Windows notification integration" };
        body.Children.Add(remove);
        body.Children.Add(new TextBlock { Text = "Power mode and charging thresholds are managed by Windows and Lenovo.", TextWrapping = TextWrapping.Wrap });
        var power = new Button { Content = "Open Windows Power & battery" };
        power.Click += (_, _) => Process.Start(new ProcessStartInfo("ms-settings:powersleep") { UseShellExecute = true });
        body.Children.Add(power);
        body.Children.Add(new TextBlock { Text = "About", Style = (Style)Application.Current.Resources["SubtitleTextBlockStyle"] });
        body.Children.Add(new TextBlock { Text = "Icon from Vovan29's Windows 95 ALL ICONS collection.", TextWrapping = TextWrapping.Wrap });
        var dialog = new ContentDialog { Title = "Settings", Content = new ScrollViewer { Content = body, MaxHeight = 550, MinWidth = 420 },
            CloseButtonText = "Close", XamlRoot = Root.XamlRoot };
        remove.Click += (_, _) => { removeRequested = true; dialog.Hide(); };
        await dialog.ShowAsync();
        _alerts.Settings.LowChargePercent = low.SelectedIndex switch { 1 => 10, 2 => 15, 3 => 20, 4 => 25, 5 => 30, _ => null };
        _alerts.Settings.HighTemperatureC = temp.SelectedIndex switch { 1 => 40, 2 => 45, 3 => 50, _ => null };
        _alerts.Settings.HealthDropPoints = health.SelectedIndex switch { 1 => 5, 2 => 10, 3 => 15, _ => null };
        try
        {
            if (removeRequested || (!windowsNotifications.IsOn && notificationsWereEnabled))
            {
                await RemoveWindowsIntegrationAsync();
                await ShowToolDialog("Windows notification integration", new TextBlock
                {
                    Text = "PSUM's Windows notification registration and delivered notifications were removed. Windows may retain a notification preferences entry. Dashboard alerts remain available while PSUM is open.",
                    TextWrapping = TextWrapping.Wrap
                });
            }
            else
            {
                _alerts.Settings.WindowsNotificationsEnabled = windowsNotifications.IsOn;
                await _alerts.SaveAsync();
                if (windowsNotifications.IsOn && !notificationsWereEnabled) RegisterWindowsNotifications();
            }
        }
        catch (Exception ex) { StatusBar.Message += $" Windows notification cleanup failed: {ex.Message}"; }
    }

    private async void BatteryReportButton_Click(object sender, RoutedEventArgs e)
    {
        var output = Path.Combine(Path.GetTempPath(), $"psum-battery-report-{DateTime.Now:yyyyMMdd-HHmmss}.html");
        try
        {
            var result = await Task.Run(async () =>
            {
                using var process = Process.Start(new ProcessStartInfo("powercfg.exe")
                {
                    UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true,
                    ArgumentList = { "/batteryreport", "/output", output }
                }) ?? throw new InvalidOperationException("Could not start powercfg.");
                string error = await process.StandardError.ReadToEndAsync();
                await process.WaitForExitAsync();
                if (process.ExitCode != 0 || !File.Exists(output)) throw new InvalidOperationException($"powercfg failed: {error}");
                return output;
            });
            Process.Start(new ProcessStartInfo(result) { UseShellExecute = true });
        }
        catch (Exception ex) { await ShowToolDialog("Battery report", new TextBlock { Text = ex.Message, TextWrapping = TextWrapping.Wrap }); }
    }

    private async void ImportDiagnosticsButton_Click(object sender, RoutedEventArgs e)
    {
        var picker = new FileOpenPicker();
        InitializeWithWindow.Initialize(picker, WindowNative.GetWindowHandle(this));
        picker.FileTypeFilter.Add(".html"); picker.FileTypeFilter.Add(".htm");
        var file = await picker.PickSingleFileAsync();
        if (file is null) return;
        try
        {
            var info = new FileInfo(file.Path);
            if (info.Length > 25 * 1024 * 1024) throw new InvalidDataException("The diagnostics export exceeds the 25 MB limit.");
            string html = await File.ReadAllTextAsync(file.Path);
            string summary = LenovoDiagnosticsParser.Summarize(html);
            await ShowToolDialog("Lenovo diagnostics", new TextBlock { Text = summary, TextWrapping = TextWrapping.Wrap });
        }
        catch (Exception ex) { await ShowToolDialog("Import diagnostics", new TextBlock { Text = ex.Message, TextWrapping = TextWrapping.Wrap }); }
    }

    private async Task ShowToolDialog(string title, UIElement content)
    {
        var scroll = new ScrollViewer { Content = content, MaxHeight = 550, MinWidth = 420 };
        await new ContentDialog { Title = title, Content = scroll, CloseButtonText = "Close", XamlRoot = Root.XamlRoot }.ShowAsync();
    }
}
