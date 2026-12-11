Imports System.IO
Imports System.Text.Json
Imports System.Xml.Linq

Public Class Form1
    Private ReadOnly poll As New System.Windows.Forms.Timer With {.interval = 15000}
    Private ReadOnly summary As New Label With {.Dock = DockStyle.Fill, .Font = New Font("Segoe UI", 14), .Padding = New Padding(20)}
    Private ReadOnly batteries As New DataGridView With {.Dock = DockStyle.Fill, .ReadOnly = True, .AllowUserToAddRows = False, .AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill, .RowHeadersVisible = False}
    Private ReadOnly history As New DataGridView With {.Dock = DockStyle.Fill, .ReadOnly = True, .AllowUserToAddRows = False, .AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill, .RowHeadersVisible = False}
    Private ReadOnly notice As New Label With {.Dock = DockStyle.Bottom, .Height = 32, .Padding = New Padding(8)}
    Private ReadOnly autoRefresh As New CheckBox With {.Text = "Refresh automatically", .Checked = True, .AutoSize = True}
    Private ReadOnly interval As New NumericUpDown With {.Minimum = 10, .Maximum = 300, .Value = 15, .Width = 70}
    Private ReadOnly threshold As New NumericUpDown With {.Minimum = 1, .Maximum = 50, .Value = 20, .Width = 70}
    Private ReadOnly alerts As New CheckBox With {.Text = "Low battery alerts", .Checked = True, .AutoSize = True}
    Private ReadOnly dark As New CheckBox With {.Text = "Dark theme", .AutoSize = True}
    Private ReadOnly tray As New NotifyIcon With {.Icon = SystemIcons.Information, .Text = "Power Management Info", .Visible = True}
    Private ReadOnly dataFolder As String = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Power Management Info")
    Private warned As Boolean
    Private loadingSettings As Boolean
    Private lastSample As DateTime = DateTime.MinValue
    Private plan As String = "Loading…"

    Public Class Preferences
        Public Property Automatic As Boolean = True
        Public Property Seconds As Integer = 15
        Public Property AlertPercent As Integer = 20
        Public Property EnableAlerts As Boolean = True
        Public Property DarkTheme As Boolean
    End Class

    Private Async Sub Form1_Load(sender As Object, e As EventArgs) Handles MyBase.Load
        Controls.Clear()
        Text = "Power Management Info · Preview 1.0"
        MinimumSize = New Size(760, 500)
        Size = New Size(1000, 640)
        Font = New Font("Segoe UI", 10)
        Dim tabs As New TabControl With {.Dock = DockStyle.Fill}
        Dim overview As New TabPage("Power")
        overview.Controls.Add(summary)
        Dim info As New TabPage("Battery information")
        info.Controls.Add(batteries)
        Dim timeline As New TabPage("Timeline")
        timeline.Controls.Add(history)
        Dim settings As New TabPage("Settings")
        Dim options As New FlowLayoutPanel With {.Dock = DockStyle.Fill, .FlowDirection = FlowDirection.TopDown, .Padding = New Padding(20), .WrapContents = False}
        options.Controls.AddRange({autoRefresh, New Label With {.Text = "Refresh interval (seconds)", .AutoSize = True}, interval, alerts, New Label With {.Text = "Alert threshold (%)", .AutoSize = True}, threshold, dark})
        settings.Controls.Add(options)
        Dim help As New TabPage("About & battery care")
        help.Controls.Add(New TextBox With {.Multiline = True, .ReadOnly = True, .Dock = DockStyle.Fill, .ScrollBars = ScrollBars.Vertical, .Text = "Power Management Info — inspired by BatteryInfoView." & vbCrLf & vbCrLf & "Power shows combined system battery status. Battery information lists every battery reported by Windows. Unknown values remain unavailable." & vbCrLf & vbCrLf & "Timeline samples are kept locally for this session; export them to CSV to save them. Settings are stored under your LocalAppData folder." & vbCrLf & vbCrLf & "Calibration: follow your laptop manufacturer's instructions. PMI does not force discharge or change charge limits. Open the Windows battery report to inspect capacity history." & vbCrLf & vbCrLf & "Documentation:" & vbCrLf & "https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-system_power_status" & vbCrLf & "https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options"})
        tabs.TabPages.AddRange({overview, info, timeline, settings, help})
        Dim toolbar As New FlowLayoutPanel With {.Dock = DockStyle.Top, .Height = 46, .Padding = New Padding(5)}
        AddButton(toolbar, "Refresh status", Sub() RefreshStatus())
        AddButton(toolbar, "Refresh battery details", Async Sub() Await RefreshDetailsAsync())
        AddButton(toolbar, "Open battery report", Async Sub() Await OpenReportAsync())
        AddButton(toolbar, "Export timeline", Sub() ExportHistory())
        Controls.Add(tabs)
        Controls.Add(toolbar)
        Controls.Add(notice)
        For Each columnName As String In {"Name", "Manufacturer", "Chemistry", "Design (mWh)", "Full charge (mWh)", "Health", "Cycles"}
            batteries.Columns.Add(columnName, columnName)
        Next
        For Each columnName As String In {"Time", "Charge (%)", "Source", "State"}
            history.Columns.Add(columnName, columnName)
        Next
        LoadPreferences()
        AddHandler poll.Tick, Sub() RefreshStatus()
        AddHandler autoRefresh.CheckedChanged, Sub() SavePreferences()
        AddHandler interval.ValueChanged, Sub() SavePreferences()
        AddHandler threshold.ValueChanged, Sub() SavePreferences()
        AddHandler alerts.CheckedChanged, Sub() SavePreferences()
        AddHandler dark.CheckedChanged, Sub() SavePreferences()
        AddHandler tray.DoubleClick, Sub()
                                         Show()
                                         WindowState = FormWindowState.Normal
                                         Activate()
                                     End Sub
        ApplyPreferences()
        RefreshStatus()
        Await RefreshDetailsAsync()
    End Sub

    Private Sub AddButton(panel As FlowLayoutPanel, caption As String, action As Action)
        Dim button As New Button With {.Text = caption, .AutoSize = True}
        AddHandler button.Click, Sub() action()
        panel.Controls.Add(button)
    End Sub

    Private Sub RefreshStatus()
        Try
            Dim s = ReadStatus()
            Dim hasBattery = s.Flags = 255 OrElse (s.Flags And 128) = 0
            Dim percentage = If(hasBattery AndAlso s.Percent <= 100, s.Percent.ToString() & "%", "Unavailable")
            Dim source = If(s.AC = 1, "AC (plugged in)", If(s.AC = 0, "DC (battery)", "Unknown"))
            Dim runtime = "Unavailable"
            If hasBattery AndAlso s.AC = 0 AndAlso s.Remaining <> UInteger.MaxValue Then
                Dim duration = TimeSpan.FromSeconds(s.Remaining)
                runtime = $"{CInt(Math.Floor(duration.TotalHours))} h {duration.Minutes} min (estimated)"
            End If
            summary.Text = $"Battery: {percentage}" & vbCrLf & vbCrLf & $"Power source: {source}" & vbCrLf & $"State: {State(s)}" & vbCrLf & $"Remaining runtime: {runtime}" & vbCrLf & $"Battery saver: {If(s.Saver = 1, "On", "Off")}" & vbCrLf & vbCrLf & $"Power plan: {plan}" & vbCrLf & $"Screen: {Screen.FromControl(Me).Bounds.Width} × {Screen.FromControl(Me).Bounds.Height}" & vbCrLf & vbCrLf & $"Updated: {DateTime.Now:T}"
            tray.Text = $"PMI · {percentage} · {State(s)}".Substring(0, Math.Min(63, $"PMI · {percentage} · {State(s)}".Length))
            If DateTime.Now.Subtract(lastSample).TotalSeconds >= CDbl(interval.Value) Then
                history.Rows.Insert(0, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"), If(hasBattery AndAlso s.Percent <= 100, s.Percent.ToString(), "Unavailable"), source, State(s))
                If history.Rows.Count > 2000 Then history.Rows.RemoveAt(history.Rows.Count - 1)
                lastSample = DateTime.Now
            End If
            Dim low = hasBattery AndAlso s.AC = 0 AndAlso s.Percent <= CInt(threshold.Value)
            If low AndAlso alerts.Checked AndAlso Not warned Then tray.ShowBalloonTip(5000, "PMI: low battery", $"Battery remaining: {percentage}. Connect your charger.", ToolTipIcon.Warning)
            warned = low
        Catch ex As Exception
            notice.Text = "Power status unavailable: " & ex.Message
        End Try
    End Sub

    Private detailsBusy As Boolean
    Private Async Function RefreshDetailsAsync() As Task
        If detailsBusy Then Return
        detailsBusy = True
        notice.Text = "Reading battery details from Windows…"
        Dim tempFile = Path.Combine(Path.GetTempPath(), "pmi-" & Guid.NewGuid().ToString("N") & ".xml")
        Try
            plan = Await RunPowercfgAsync("/getactivescheme")
            Await RunPowercfgAsync("/batteryreport", "/xml", "/output", tempFile)
            Dim document = XDocument.Load(tempFile)
            batteries.Rows.Clear()
            For Each battery In document.Descendants().Where(Function(n) n.Name.LocalName = "Battery" AndAlso n.Parent IsNot Nothing AndAlso n.Parent.Name.LocalName = "Batteries")
                Dim design As Double
                Dim full As Double
                Double.TryParse(Field(battery, "DesignCapacity"), Globalization.NumberStyles.Any, Globalization.CultureInfo.InvariantCulture, design)
                Double.TryParse(Field(battery, "FullChargeCapacity"), Globalization.NumberStyles.Any, Globalization.CultureInfo.InvariantCulture, full)
                batteries.Rows.Add(Field(battery, "Id"), Field(battery, "Manufacturer"), Field(battery, "Chemistry"), If(design > 0, design.ToString("N0"), "Unavailable"), If(full > 0, full.ToString("N0"), "Unavailable"), If(design > 0 AndAlso full > 0, (full / design).ToString("P1"), "Unavailable"), Field(battery, "CycleCount"))
            Next
            notice.Text = If(batteries.Rows.Count = 0, "Windows reported no installed batteries.", $"Windows reported {batteries.Rows.Count} battery/batteries. Capacity is supplied by the hardware.")
        Catch ex As Exception
            batteries.Rows.Clear()
            notice.Text = "Battery details unavailable: " & ex.Message
        Finally
            Try
                If File.Exists(tempFile) Then File.Delete(tempFile)
            Catch ex As IOException
            End Try
            detailsBusy = False
            RefreshStatus()
        End Try
    End Function

    Private Function Field(element As XElement, name As String) As String
        Dim child = element.Elements().FirstOrDefault(Function(n) n.Name.LocalName = name)
        Return If(child Is Nothing OrElse String.IsNullOrWhiteSpace(child.Value), "Unavailable", child.Value)
    End Function

    Private Async Function OpenReportAsync() As Task
        Try
            Directory.CreateDirectory(dataFolder)
            Dim report = Path.Combine(dataFolder, "battery-report-" & Guid.NewGuid().ToString("N") & ".html")
            Await RunPowercfgAsync("/batteryreport", "/output", report)
            Process.Start(New ProcessStartInfo(report) With {.UseShellExecute = True})
            notice.Text = "Battery report opened: " & report
        Catch ex As Exception
            notice.Text = "Cannot open battery report: " & ex.Message
        End Try
    End Function

    Private Sub ExportHistory()
        Using dialog As New SaveFileDialog With {.Filter = "CSV files|*.csv", .FileName = "PMI-timeline.csv"}
            If dialog.ShowDialog() <> DialogResult.OK Then Return
            Try
                Dim lines As New List(Of String) From {"Time,Charge (%),Source,State"}
                For Each row As DataGridViewRow In history.Rows
                    lines.Add(String.Join(",", row.Cells.Cast(Of DataGridViewCell).Select(Function(c) """" & CStr(c.Value).Replace("""", """""") & """")))
                Next
                File.WriteAllLines(dialog.FileName, lines, New Text.UTF8Encoding(True))
                notice.Text = "Timeline exported."
            Catch ex As Exception
                notice.Text = "Export failed: " & ex.Message
            End Try
        End Using
    End Sub

    Private Sub LoadPreferences()
        loadingSettings = True
        Try
            Dim fileName = Path.Combine(dataFolder, "settings.json")
            If File.Exists(fileName) Then
                Dim prefs = JsonSerializer.Deserialize(Of Preferences)(File.ReadAllText(fileName))
                If prefs IsNot Nothing Then
                    autoRefresh.Checked = prefs.Automatic
                    interval.Value = Math.Clamp(prefs.Seconds, 10, 300)
                    threshold.Value = Math.Clamp(prefs.AlertPercent, 1, 50)
                    alerts.Checked = prefs.EnableAlerts
                    dark.Checked = prefs.DarkTheme
                End If
            End If
        Catch ex As Exception
            notice.Text = "Settings could not be loaded; using defaults."
        Finally
            loadingSettings = False
        End Try
    End Sub

    Private Sub SavePreferences()
        If loadingSettings Then Return
        ApplyPreferences()
        Try
            Directory.CreateDirectory(dataFolder)
            File.WriteAllText(Path.Combine(dataFolder, "settings.json"), JsonSerializer.Serialize(New Preferences With {.Automatic = autoRefresh.Checked, .Seconds = CInt(interval.Value), .AlertPercent = CInt(threshold.Value), .EnableAlerts = alerts.Checked, .DarkTheme = dark.Checked}))
        Catch ex As Exception
            notice.Text = "Settings could not be saved: " & ex.Message
        End Try
    End Sub

    Private Sub ApplyPreferences()
        poll.Interval = CInt(interval.Value) * 1000
        poll.Enabled = autoRefresh.Checked
        ApplyTheme(Me)
    End Sub

    Private Sub ApplyTheme(control As Control)
        control.BackColor = If(dark.Checked, Color.FromArgb(32, 34, 38), SystemColors.Control)
        control.ForeColor = If(dark.Checked, Color.WhiteSmoke, SystemColors.ControlText)
        If TypeOf control Is DataGridView Then
            Dim grid = DirectCast(control, DataGridView)
            grid.BackgroundColor = control.BackColor
            grid.DefaultCellStyle.BackColor = control.BackColor
            grid.DefaultCellStyle.ForeColor = control.ForeColor
        End If
        For Each child As Control In control.Controls
            ApplyTheme(child)
        Next
    End Sub

    Protected Overrides Sub OnFormClosed(e As FormClosedEventArgs)
        poll.Dispose()
        tray.Dispose()
        MyBase.OnFormClosed(e)
    End Sub

    Private Sub CheckBox1_CheckedChanged(sender As Object, e As EventArgs)

    End Sub
End Class

