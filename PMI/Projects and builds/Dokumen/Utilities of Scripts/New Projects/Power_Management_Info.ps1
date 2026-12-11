#requires -Version 5.1
<#
.SYNOPSIS
    PowerSimple Battery Analyzer / Power Management Info preview.

.DESCRIPTION
    Rebuilt read-only battery and power dashboard inspired by the user's
    "Power Management Info PREVIEW" readme and BatteryInfoView-style reporting.
    It shows AC/DC state, battery status, chemistry, power statistics, installed
    battery list, screen resolution, Lenovo battery details when available, and
    optional timeline/report export.

    Calibration is presented as guidance only. This script does not force
    charge/discharge, write EEPROM, clear battery flags, or modify firmware.

.PARAMETER Export
    Export Markdown and JSON reports to "PowerSimple Reports".

.PARAMETER TimelineMinutes
    Capture timeline samples for the given number of minutes.

.PARAMETER SampleIntervalSeconds
    Timeline sample interval. Default is 30 seconds.

.PARAMETER Theme
    Console color theme: Classic, Light, or Dark.

.PARAMETER PassThru
    Return the analyzer object.

.EXAMPLE
    .\PowerSimple_Battery_Analyzer.ps1

.EXAMPLE
    .\PowerSimple_Battery_Analyzer.ps1 -Export -TimelineMinutes 5
#>

[CmdletBinding()]
param(
    [switch]$Export,

    [ValidateRange(0, 1440)]
    [int]$TimelineMinutes = 0,

    [ValidateRange(5, 3600)]
    [int]$SampleIntervalSeconds = 30,

    [ValidateSet("Classic", "Light", "Dark")]
    [string]$Theme = "Classic",

    [switch]$PassThru
)

$script:Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:ReportRoot = Join-Path $script:Root "PowerSimple Reports"
$script:Version = "1.0"

function Get-PmiTheme {
    param([string]$Name)
    switch ($Name) {
        "Light"   { @{ Accent = "Blue"; Muted = "DarkGray"; Good = "Green"; Warn = "DarkYellow"; Bad = "Red"; Text = "Black" } }
        "Dark"    { @{ Accent = "Cyan"; Muted = "DarkGray"; Good = "Green"; Warn = "Yellow"; Bad = "Red"; Text = "White" } }
        default   { @{ Accent = "Cyan"; Muted = "Gray"; Good = "Green"; Warn = "Yellow"; Bad = "Red"; Text = "White" } }
    }
}

function Get-SafeProperty {
    param($Object, [string]$Name, $Default = $null)
    if ($null -eq $Object) { return $Default }
    $prop = $Object.PSObject.Properties[$Name]
    if ($prop) { return $prop.Value }
    return $Default
}

function Convert-ToDoubleOrNull {
    param($Value)
    if ($null -eq $Value -or $Value -eq "") { return $null }
    if ($Value -is [int] -or $Value -is [long] -or $Value -is [double] -or $Value -is [decimal]) {
        return [double]$Value
    }
    $text = ([string]$Value).Trim() -replace ",", "."
    $match = [regex]::Match($text, "-?\d+(\.\d+)?")
    if ($match.Success) { return [double]$match.Value }
    return $null
}

function Convert-CapacityToWh {
    param($Value)
    $number = Convert-ToDoubleOrNull $Value
    if ($null -eq $number) { return $null }
    if ($number -gt 1000) { return [math]::Round($number / 1000, 2) }
    return [math]::Round($number, 2)
}

function Get-HealthPercent {
    param($Full, $Design)
    $f = Convert-ToDoubleOrNull $Full
    $d = Convert-ToDoubleOrNull $Design
    if ($null -eq $f -or $null -eq $d -or $d -le 0) { return $null }
    return [math]::Round(($f / $d) * 100, 2)
}

function Convert-Chemistry {
    param($Value)
    $map = @{
        1 = "Other"; 2 = "Unknown"; 3 = "Lead Acid"; 4 = "Nickel Cadmium"
        5 = "Nickel Metal Hydride"; 6 = "Lithium Ion"; 7 = "Zinc Air"
        8 = "Lithium Polymer"
    }
    $n = Convert-ToDoubleOrNull $Value
    if ($null -ne $n -and $map.ContainsKey([int]$n)) { return $map[[int]$n] }
    if ($Value) { return [string]$Value }
    return "Unknown / Future chemistry"
}

function Convert-BatteryStatus {
    param($Value)
    $map = @{
        1 = "Discharging"; 2 = "AC power"; 3 = "Fully charged"; 4 = "Low"
        5 = "Critical"; 6 = "Charging"; 7 = "Charging and high"
        8 = "Charging and low"; 9 = "Charging and critical"; 10 = "Undefined"
        11 = "Partially charged"
    }
    $n = Convert-ToDoubleOrNull $Value
    if ($null -ne $n -and $map.ContainsKey([int]$n)) { return $map[[int]$n] }
    if ($Value) { return [string]$Value }
    return "Unknown"
}

function Get-PowerState {
    $win32 = @(Get-CimInstance -ClassName Win32_Battery -ErrorAction SilentlyContinue)
    $status = if ($win32.Count -gt 0) { Convert-BatteryStatus (Get-SafeProperty $win32[0] "BatteryStatus") } else { "No battery" }
    $acDc = if ($status -match "AC power|Charging|Fully charged") { "AC" } elseif ($status -eq "No battery") { "Unknown" } else { "DC" }
    $critical = $false
    if ($win32.Count -gt 0) {
        $pct = Convert-ToDoubleOrNull (Get-SafeProperty $win32[0] "EstimatedChargeRemaining")
        $critical = ($status -match "Critical" -or ($null -ne $pct -and $pct -le 10))
    }
    [PSCustomObject]@{
        ACDC     = $acDc
        Status   = $status
        Critical = $critical
    }
}

function Get-LenovoBatteryRows {
    $modulePath = Join-Path $script:Root "Lenovo_Battery.psm1"
    if (-not (Test-Path -LiteralPath $modulePath)) { return @() }
    try {
        Import-Module $modulePath -Force -ErrorAction Stop
        if (-not (Get-Command Get-RTLenovoBattery -ErrorAction SilentlyContinue)) { return @() }
        $rows = @(Get-RTLenovoBattery -TemperatureUnit C -ErrorAction Stop)
        return $rows
    }
    catch {
        Write-Warning "Lenovo battery details unavailable: $($_.Exception.Message)"
        return @()
    }
}

function Get-PmiBatteryList {
    $lenovo = @(Get-LenovoBatteryRows)
    $items = @()
    if ($lenovo.Count -gt 0) {
        foreach ($b in ($lenovo | Select-Object -First 4)) {
            $design = Convert-CapacityToWh (Get-SafeProperty $b "DesignCapacity")
            $full = Convert-CapacityToWh (Get-SafeProperty $b "FullChargeCapacity")
            $health = Convert-ToDoubleOrNull (Get-SafeProperty $b "BatteryHealth")
            if ($null -eq $health) { $health = Get-HealthPercent $full $design }
            $items += [PSCustomObject]@{
                Source           = "Lenovo_Battery"
                ID               = Get-SafeProperty $b "BatteryID" "Lenovo Battery"
                Manufacturer     = Get-SafeProperty $b "Manufacturer" "Lenovo/Unknown"
                Chemistry        = Convert-Chemistry (Get-SafeProperty $b "DeviceChemistry")
                Status           = Get-SafeProperty $b "Status" (Get-SafeProperty $b "Condition" "Unknown")
                DesignWh         = $design
                FullWh           = $full
                RemainingWh      = Convert-CapacityToWh (Get-SafeProperty $b "RemainingCapacity")
                RemainingPercent = Convert-ToDoubleOrNull (Get-SafeProperty $b "RemainingPercentage")
                HealthPercent    = $health
                WearPercent      = if ($null -ne $health) { [math]::Round(100 - $health, 2) } else { $null }
                CycleCount       = Convert-ToDoubleOrNull (Get-SafeProperty $b "CycleCount")
                TemperatureC     = Convert-ToDoubleOrNull (Get-SafeProperty $b "Temperature")
                Voltage          = Get-SafeProperty $b "Voltage"
                FirstUseDate     = Get-SafeProperty $b "FirstUseDate"
                FRUPartNumber    = Get-SafeProperty $b "FRUPartNumber"
            }
        }
        return $items
    }

    $static = @(Get-CimInstance -Namespace root\wmi -ClassName BatteryStaticData -ErrorAction SilentlyContinue)
    $fullRows = @(Get-CimInstance -Namespace root\wmi -ClassName BatteryFullChargedCapacity -ErrorAction SilentlyContinue)
    $statusRows = @(Get-CimInstance -Namespace root\wmi -ClassName BatteryStatus -ErrorAction SilentlyContinue)
    $win32 = @(Get-CimInstance -ClassName Win32_Battery -ErrorAction SilentlyContinue)
    $max = ($static.Count, $fullRows.Count, $statusRows.Count, $win32.Count | Measure-Object -Maximum).Maximum
    if ($max -gt 4) { $max = 4 }

    for ($i = 0; $i -lt $max; $i++) {
        $s = if ($i -lt $static.Count) { $static[$i] } else { $null }
        $f = if ($i -lt $fullRows.Count) { $fullRows[$i] } else { $null }
        $st = if ($i -lt $statusRows.Count) { $statusRows[$i] } else { $null }
        $w = if ($i -lt $win32.Count) { $win32[$i] } else { $null }
        $design = Get-SafeProperty $s "DesignedCapacity"
        $full = Get-SafeProperty $f "FullChargedCapacity"
        $health = Get-HealthPercent $full $design
        $items += [PSCustomObject]@{
            Source           = "Windows ACPI/WMI"
            ID               = Get-SafeProperty $s "InstanceName" (Get-SafeProperty $w "DeviceID" "Battery $($i + 1)")
            Manufacturer     = Get-SafeProperty $w "Name" "Unknown"
            Chemistry        = Convert-Chemistry (Get-SafeProperty $w "Chemistry")
            Status           = Convert-BatteryStatus (Get-SafeProperty $w "BatteryStatus")
            DesignWh         = Convert-CapacityToWh $design
            FullWh           = Convert-CapacityToWh $full
            RemainingWh      = Convert-CapacityToWh (Get-SafeProperty $st "RemainingCapacity")
            RemainingPercent = Get-SafeProperty $w "EstimatedChargeRemaining"
            HealthPercent    = $health
            WearPercent      = if ($null -ne $health) { [math]::Round(100 - $health, 2) } else { $null }
            CycleCount       = $null
            TemperatureC     = $null
            Voltage          = Get-SafeProperty $st "Voltage"
            FirstUseDate     = $null
            FRUPartNumber    = $null
        }
    }
    return $items
}

function Get-PmiVerdict {
    param($Battery)
    $health = Convert-ToDoubleOrNull $Battery.HealthPercent
    $cycles = Convert-ToDoubleOrNull $Battery.CycleCount
    if ($Battery.Status -match "Critical|Error|Failed") { return "Critical" }
    if ($null -eq $health) { return "Unknown" }
    if ($health -lt 40 -or ($null -ne $cycles -and $cycles -gt 1000)) { return "Poor" }
    if ($health -lt 60 -or ($null -ne $cycles -and $cycles -gt 500)) { return "Fair" }
    if ($health -lt 80) { return "Monitor" }
    return "Good"
}

function Get-ScreenResolution {
    try {
        Add-Type -AssemblyName System.Windows.Forms -ErrorAction SilentlyContinue
        $screen = [System.Windows.Forms.Screen]::PrimaryScreen
        if ($screen) { return "$($screen.Bounds.Width) x $($screen.Bounds.Height)" }
    }
    catch {}
    return "Unavailable"
}

function Start-PmiTimeline {
    param([int]$Minutes, [int]$Interval)
    if ($Minutes -le 0) { return @() }
    $samples = New-Object System.Collections.Generic.List[object]
    $end = (Get-Date).AddMinutes($Minutes)
    while ((Get-Date) -lt $end) {
        $state = Get-PowerState
        $b = @(Get-CimInstance -ClassName Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1)
        $s = @(Get-CimInstance -Namespace root\wmi -ClassName BatteryStatus -ErrorAction SilentlyContinue | Select-Object -First 1)
        $sample = [PSCustomObject]@{
            Time             = Get-Date
            ACDC             = $state.ACDC
            PowerState       = $state.Status
            Percent          = if ($b.Count -gt 0) { Get-SafeProperty $b[0] "EstimatedChargeRemaining" } else { $null }
            RemainingMWh     = if ($s.Count -gt 0) { Get-SafeProperty $s[0] "RemainingCapacity" } else { $null }
            Rate             = if ($s.Count -gt 0) { Get-SafeProperty $s[0] "Rate" } else { $null }
            Voltage          = if ($s.Count -gt 0) { Get-SafeProperty $s[0] "Voltage" } else { $null }
        }
        $samples.Add($sample) | Out-Null
        Write-Host ("  {0} {1,-3} {2,3}% rate={3} voltage={4}" -f $sample.Time.ToString("HH:mm:ss"), $sample.ACDC, $sample.Percent, $sample.Rate, $sample.Voltage)
        Start-Sleep -Seconds $Interval
    }
    return @($samples)
}

function New-PmiReport {
    param($Analysis)
    if (-not (Test-Path -LiteralPath $script:ReportRoot)) {
        New-Item -ItemType Directory -Path $script:ReportRoot | Out-Null
    }
    $stamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
    $md = Join-Path $script:ReportRoot "PowerSimple_Battery_Analyzer_$stamp.md"
    $json = Join-Path $script:ReportRoot "PowerSimple_Battery_Analyzer_$stamp.json"
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("# PowerSimple Battery Analyzer - Power Management Info")
    $lines.Add("")
    $lines.Add("- Generated: $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss zzz'))")
    $lines.Add("- Version: $script:Version")
    $lines.Add("- AC/DC Power: $($Analysis.PowerState.ACDC)")
    $lines.Add("- Power State: $($Analysis.PowerState.Status)")
    $lines.Add("- Screen Resolution: $($Analysis.ScreenResolution)")
    $lines.Add("")
    $lines.Add("## Installed Batteries")
    foreach ($battery in $Analysis.Batteries) {
        $lines.Add("")
        $lines.Add("### $($battery.ID)")
        $lines.Add("- Verdict: $($battery.Verdict)")
        $lines.Add("- Source: $($battery.Source)")
        $lines.Add("- Chemistry: $($battery.Chemistry)")
        $lines.Add("- Status: $($battery.Status)")
        $lines.Add("- Health/Wear: $($battery.HealthPercent)% / $($battery.WearPercent)%")
        $lines.Add("- Capacity: $($battery.FullWh) Wh full / $($battery.DesignWh) Wh design")
        $lines.Add("- Remaining: $($battery.RemainingPercent)% / $($battery.RemainingWh) Wh")
        $lines.Add("- Cycles: $($battery.CycleCount)")
        $lines.Add("- Temperature: $($battery.TemperatureC) C")
    }
    $lines.Add("")
    $lines.Add("## Calibration")
    $lines.Add("PowerSimple shows calibration guidance only. Use Lenovo Vantage or OEM tools for validated calibration workflows.")
    if ($Analysis.Timeline.Count -gt 0) {
        $lines.Add("")
        $lines.Add("## Timeline")
        $lines.Add("| Time | AC/DC | State | Percent | Rate | Voltage |")
        $lines.Add("| --- | --- | --- | ---: | ---: | ---: |")
        foreach ($sample in $Analysis.Timeline) {
            $lines.Add("| $($sample.Time.ToString('HH:mm:ss')) | $($sample.ACDC) | $($sample.PowerState) | $($sample.Percent) | $($sample.Rate) | $($sample.Voltage) |")
        }
    }
    Set-Content -LiteralPath $md -Value $lines -Encoding UTF8
    $Analysis | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $json -Encoding UTF8
    [PSCustomObject]@{ Markdown = $md; Json = $json }
}

function Show-PmiDashboard {
    param($Analysis, $Palette)
    Write-Host ""
    Write-Host "Power Management Info PREVIEW - PowerSimple Battery Analyzer" -ForegroundColor $Palette.Accent
    Write-Host "Inspired by BatteryInfoView and rebuilt for Lenovo/Windows telemetry" -ForegroundColor $Palette.Muted
    Write-Host ("=" * 78)
    Write-Host "AC/DC Power       : $($Analysis.PowerState.ACDC)"
    Write-Host "Power State       : $($Analysis.PowerState.Status)"
    Write-Host "Screen Resolution : $($Analysis.ScreenResolution)"
    Write-Host "Theme             : $Theme"
    Write-Host ""
    Write-Host "[ Battery List ]" -ForegroundColor $Palette.Accent
    if ($Analysis.Batteries.Count -eq 0) {
        Write-Host "No installed battery was detected." -ForegroundColor $Palette.Warn
        return
    }
    foreach ($battery in $Analysis.Batteries) {
        $color = switch ($battery.Verdict) {
            "Good" { $Palette.Good }
            "Monitor" { $Palette.Accent }
            "Fair" { $Palette.Warn }
            "Poor" { $Palette.Bad }
            "Critical" { $Palette.Bad }
            default { $Palette.Text }
        }
        Write-Host ""
        Write-Host "Battery $($battery.Index): $($battery.ID)" -ForegroundColor $Palette.Text
        Write-Host "  Verdict      : $($battery.Verdict)" -ForegroundColor $color
        Write-Host "  Source       : $($battery.Source)" -ForegroundColor $Palette.Muted
        Write-Host "  Status       : $($battery.Status)"
        Write-Host "  Chemistry    : $($battery.Chemistry)"
        Write-Host "  Health/Wear  : $($battery.HealthPercent)% / $($battery.WearPercent)%"
        Write-Host "  Capacity     : $($battery.FullWh) Wh full / $($battery.DesignWh) Wh design"
        Write-Host "  Remaining    : $($battery.RemainingPercent)% / $($battery.RemainingWh) Wh"
        Write-Host "  Cycles       : $(if ($null -ne $battery.CycleCount) { $battery.CycleCount } else { 'N/A' })"
        Write-Host "  Temp/Voltage : $(if ($null -ne $battery.TemperatureC) { "$($battery.TemperatureC) C" } else { 'N/A' }) / $($battery.Voltage)"
    }
    Write-Host ""
    Write-Host "[ PMI Features ]" -ForegroundColor $Palette.Accent
    Write-Host "Tabs: Dashboard, Info, List, Timeline, Settings are represented as console sections."
    Write-Host "Calibrate: guidance only; use Lenovo Vantage/OEM tooling for controlled calibration."
    Write-Host "PMISync: export Markdown/JSON and reuse the generated list in other tools."
}

$palette = Get-PmiTheme -Name $Theme
$powerState = Get-PowerState
$batteries = @(Get-PmiBatteryList)
$index = 0
foreach ($battery in $batteries) {
    $index++
    Add-Member -InputObject $battery -NotePropertyName Index -NotePropertyValue $index -Force
    Add-Member -InputObject $battery -NotePropertyName Verdict -NotePropertyValue (Get-PmiVerdict -Battery $battery) -Force
}

if ($TimelineMinutes -gt 0) {
    Write-Host ""
    Write-Host "[ Timeline ]" -ForegroundColor $palette.Accent
    Write-Host "Capturing $TimelineMinutes minute(s), every $SampleIntervalSeconds second(s)..." -ForegroundColor $palette.Muted
}
$timeline = @(Start-PmiTimeline -Minutes $TimelineMinutes -Interval $SampleIntervalSeconds)

$analysis = [PSCustomObject]@{
    Name             = "PowerSimple Battery Analyzer"
    PmiVersion       = $script:Version
    GeneratedAt      = Get-Date
    ComputerName     = $env:COMPUTERNAME
    PowerState       = $powerState
    ScreenResolution = Get-ScreenResolution
    Batteries        = $batteries
    Timeline         = $timeline
}

Show-PmiDashboard -Analysis $analysis -Palette $palette

if ($Export) {
    $paths = New-PmiReport -Analysis $analysis
    Write-Host ""
    Write-Host "Reports exported:" -ForegroundColor $palette.Good
    Write-Host "  Markdown : $($paths.Markdown)"
    Write-Host "  JSON     : $($paths.Json)"
}

if ($PassThru) { $analysis }
