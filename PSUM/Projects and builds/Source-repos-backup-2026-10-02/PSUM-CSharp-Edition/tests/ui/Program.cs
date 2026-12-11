using PSUM_CSharp_Edition;
using PSUM_CSharp_Edition.Services;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        ApplicationConfiguration.Initialize();
        Run(false, false, args.Contains("--preview"));
        Run(true, false);
        Run(false, true);
        RunAutomaticRefresh();
        Console.WriteLine("UI smoke checks passed: populated view, identifier masking, empty state, resize, and close during refresh.");
    }

    private static IEnumerable<Control> Descendants(Control parent) => parent.Controls.Cast<Control>()
        .SelectMany(c => new[] { c }.Concat(Descendants(c)));

    private static void RunAutomaticRefresh()
    {
        string directory = Path.Combine(Path.GetTempPath(), "PSUM-auto-" + Guid.NewGuid().ToString("N"));
        var store = new LocalBatteryStore(directory);
        store.SaveSettings(new(15, true));
        var provider = new Fixture(false, false);
        using var form = new Form1(new BatteryCollector(provider), directory) { Opacity = 0, ShowInTaskbar = false };
        using var timer = new System.Windows.Forms.Timer { Interval = 100 };
        var elapsed = System.Diagnostics.Stopwatch.StartNew();
        Exception? failure = null;
        timer.Tick += (_, _) =>
        {
            try
            {
                string path = Path.Combine(directory, "history.jsonl");
                if (File.Exists(path) && File.ReadLines(path).Count() >= 2)
                {
                    if (elapsed.Elapsed.TotalSeconds < 15 || provider.Collections != 2)
                        throw new Exception("Automatic collection interval or count is incorrect.");
                    form.Close();
                }
                else if (elapsed.Elapsed.TotalSeconds > 25) throw new Exception("Automatic refresh did not append a second sample.");
            }
            catch (Exception ex) { failure = ex; form.Close(); }
        };
        form.Shown += (_, _) => timer.Start();
        Application.Run(form);
        Directory.Delete(directory, true);
        if (failure is not null) throw failure;
        Console.WriteLine("PASS: timed automatic refresh appends a second history sample.");
    }

    private static void Run(bool empty, bool slow, bool preview = false)
    {
        string dataDirectory = Path.Combine(Path.GetTempPath(), "PSUM-ui-" + Guid.NewGuid().ToString("N"));
        var store = new LocalBatteryStore(dataDirectory);
        store.SaveSettings(new MonitoringSettings(0, false));
        using var form = new Form1(new BatteryCollector(new Fixture(empty, slow)), dataDirectory) { Opacity = 0, ShowInTaskbar = false };
        var initialControls = Descendants(form).ToArray();
        if (!new[] { "batterySelector", "refreshButton", "showIdentifiers", "chargeLabel", "chargeBar", "messageLabel", "updatedLabel", "detailsGrid", "toolbar", "layout" }
                .All(name => initialControls.Any(c => c.Name == name)) ||
            initialControls.Single(c => c.Name == "refreshButton").Text != "Refresh (F5)" ||
            initialControls.OfType<DataGridView>().Single().Columns.Count != 2 ||
            initialControls.OfType<TableLayoutPanel>().Single().Controls.Count != 6)
            throw new Exception("Form controls are not completely initialized before Shown.");
        using var timer = new System.Windows.Forms.Timer { Interval = 50 };
        Exception? failure = null;
        int ticks = 0;
        timer.Tick += (_, _) =>
        {
            try
            {
                if (slow) { form.Close(); return; }
                var controls = Descendants(form).ToArray();
                if (!controls.OfType<Label>().Any(l => l.Text.StartsWith("Last refreshed:")))
                {
                    if (++ticks > 100) throw new Exception("Initial refresh did not complete.");
                    return;
                }
                var grid = controls.OfType<DataGridView>().Single();
                var selector = controls.OfType<ComboBox>().Single(c => c.Name == "batterySelector");
                if (empty)
                {
                    if (selector.Items.Count != 0 || !controls.OfType<Label>().Any(l => l.Text == "No battery readings available"))
                        throw new Exception("Missing empty state.");
                }
                else
                {
                    string? Reading(string name) => grid.Rows.Cast<DataGridViewRow>()
                        .Single(r => r.Cells[0].Value?.ToString() == name).Cells[1].Value?.ToString();
                    if (selector.Items.Count != 1 || Reading("Charge remaining") != "42%" || Reading("Serial number") != "Hidden")
                        throw new Exception("Battery fields or masking failed.");
                    if (Reading("Status") != "Idle" || Reading("Charging advisory")?.Contains("may be temporarily suspended") != true)
                        throw new Exception("Elevated temperature advisory or neutral idle state is missing.");
                    if (preview)
                    {
                        Directory.CreateDirectory("artifacts");
                        using var bitmap = new System.Drawing.Bitmap(form.Width, form.Height);
                        form.DrawToBitmap(bitmap, new System.Drawing.Rectangle(0, 0, form.Width, form.Height));
                        bitmap.Save("artifacts/ui-smoke.png");
                    }
                    controls.OfType<CheckBox>().Single(c => c.Name == "showIdentifiers").Checked = true;
                    if (Reading("Serial number") != "fixture-serial") throw new Exception("Identifier reveal failed.");
                    form.Size = form.MinimumSize;
                    form.PerformLayout();
                    if (grid.Height < 50 || grid.Width < 200) throw new Exception("Details collapsed at minimum size.");
                }
                var interval = controls.OfType<ComboBox>().Single(c => c.Name == "refreshInterval");
                if (interval.SelectedIndex != 0) throw new Exception("Saved manual interval was not loaded.");
                interval.SelectedIndex = 3;
                controls.OfType<CheckBox>().Single(c => c.Name == "recordHistory").Checked = true;
                if (store.LoadSettings() != new MonitoringSettings(60, true)) throw new Exception("Monitoring settings were not persisted.");
                form.Close();
            }
            catch (Exception exception) { failure = exception; form.Close(); }
        };
        form.Shown += (_, _) => timer.Start();
        Application.Run(form);
        Directory.Delete(dataDirectory, true);
        if (failure is not null) throw failure;
    }

    private sealed class Fixture(bool empty, bool slow) : IWmiQuery
    {
        public int Collections;
        public WmiQueryResult Query(string nameSpace, string className)
        {
            if (className == "BatteryStaticData") Interlocked.Increment(ref Collections);
            if (slow) Thread.Sleep(500);
            if (empty) return new([]);
            return className switch
            {
                "BatteryStaticData" => new([new WmiRow(new Dictionary<string, object?> { ["InstanceName"] = "pack", ["SerialNumber"] = "fixture-serial" })]),
                "Win32_Battery" => new([new WmiRow(new Dictionary<string, object?> { ["EstimatedChargeRemaining"] = 42 })]),
                "BatteryStatus" => new([new WmiRow(new Dictionary<string, object?> { ["InstanceName"] = "pack", ["Charging"] = false, ["Discharging"] = false, ["PowerOnline"] = true })]),
                "BatteryTemperature" => new([new WmiRow(new Dictionary<string, object?> { ["InstanceName"] = "pack", ["Temperature"] = 3231.5 })]),
                _ => new([])
            };
        }
    }
}
