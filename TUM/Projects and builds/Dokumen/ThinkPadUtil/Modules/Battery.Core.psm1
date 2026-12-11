# =============================================================================
# ThinkPad Utility Management — Battery.Core
# Core battery data — WMI queries, health classification, static data, full charge, comprehensive analysis
# =============================================================================

function Get-BatteryClassification {
    param(
        [object]$DesignCapacity,
        [object]$FullChargeCapacity,
        [object]$CycleCount,
        [string]$BatteryStatus = "Unknown",
        [string]$Manufacturer = "Unknown",

        # Optional: pass a pre-computed health percentage to bypass the internal
        # int64 capacity parse. Used by callers (e.g. Lenovo_Battery path) that
        # receive capacity as localised decimal strings ("39,96Wh") and have
        # already calculated the percentage themselves with double arithmetic.
        # When supplied and > 0, DesignCapacity / FullChargeCapacity are ignored
        # for the health calculation — all other logic (genuineness, cycle count,
        # classification thresholds) still runs normally.
        [double]$PrecomputedHealthPercent = 0
    )

    $HealthPercent = 0
    $Classification = "Unknown"
    $Severity = 3
    $FailureFlag = $false
    $Message = ""

    # Calculate health percentage
    # If a pre-computed value was supplied, use it directly and skip the
    # int64 capacity parse which would fail on decimal Wh strings.
    if ($PrecomputedHealthPercent -gt 0) {
        $HealthPercent = [math]::Round($PrecomputedHealthPercent, 2)
    }
    else {
        [int64]$fc = 0
        [int64]$dc = 0

        if ($FullChargeCapacity -and $DesignCapacity -and
        [int64]::TryParse([string]$FullChargeCapacity, [ref]$fc) -and
        [int64]::TryParse([string]$DesignCapacity, [ref]$dc) -and
        $dc -gt 0) {
            $HealthPercent = [math]::Round(($fc / $dc) * 100, 2)
        }
        else {
            $Message = "Unable to calculate health: invalid capacity values"
            $Severity = 3
            $FailureFlag = $true
            return [PSCustomObject]@{
                HealthPercent  = $HealthPercent
                Classification = $Classification
                Severity       = $Severity
                FailureFlag    = $FailureFlag
                Message        = $Message
            }
        }
    }

    # Parse cycle count
    [int64]$cycles = 0
    if ($CycleCount) {
        $cycleStr = $CycleCount.ToString() -replace '\D', ''
        [int64]::TryParse($cycleStr, [ref]$cycles) | Out-Null
    }

    # Classify battery health and determine severity
    # Check for critical conditions — any status outside the known-good set
    # (or an explicit failure keyword) is treated as critical.
    $isCriticalStatus = if ($BatteryStatus -and $BatteryStatus -ne "Unknown" -and $BatteryStatus -ne "N/A") {
        $normalStates = @("OK", "Discharging", "Charging", "Unknown")
        (-not ($normalStates -contains $BatteryStatus)) -or ($BatteryStatus -match "Failed|Critical|Error|Degraded")
    } else {
        $false
    }

    if ($isCriticalStatus -or $HealthPercent -lt 20 -or $cycles -gt 1500) {
        $Classification = "Critical"
        $Severity = 4
        $FailureFlag = $true
        $Message = "The battery reports a failure and needs to be replaced as soon as possible."
    }
    elseif ($HealthPercent -lt 40 -or ($cycles -gt 1000 -and $HealthPercent -lt 60)) {
        $Classification = "Poor"
        $Severity = 3
        $Message = "Battery health is poor. Consider replacement soon."
    }
    elseif ($HealthPercent -lt 60 -or ($cycles -gt 500 -and $HealthPercent -lt 75)) {
        $Classification = "Fair"
        $Severity = 2
        $Message = "The battery is functioning correctly, but due to normal aging of the battery, the battery life between charges is now significantly shorter than when it was new."
    }
    elseif ($HealthPercent -lt 80) {
        # Warning tier — aligns with Lenovo Vantage's updated alert threshold.
        # Vantage now flags batteries below 80% as needing attention.
        # This tier surfaces the same early signal while keeping the existing
        # Fair / Poor / Critical thresholds intact for backwards compatibility.
        $Classification = "Warning"
        $Severity = 1
        $Message = "Battery health is below 80%. Lenovo Vantage recommends attention at this level. Monitor battery life and consider replacement if runtime becomes insufficient."
    }
    else {
        $Classification = "Good"
        $Severity = 0
        $Message = "Battery health is good."
    }

    return [PSCustomObject]@{
        HealthPercent  = $HealthPercent
        Classification = $Classification
        Severity       = $Severity
        FailureFlag    = $FailureFlag
        Message        = $Message
    }
}


function Get-BatteryAlertState {
    <#
    .SYNOPSIS
    Queries all batteries at startup and caches per-battery health results in
    $script:BatteryAlert. Subsequent calls return the cached object.

    .DESCRIPTION
    Most users only open this script after something has already gone wrong —
    the laptop dies unexpectedly, shuts off mid-use, or won't charge past a
    low percentage. By querying health at startup and surfacing a summary in
    the header and menu on every screen, the alert is impossible to miss even
    for users who don't know which menu option to pick.

    PowerBridge ThinkPads (T440, T450, T460, W540 series and similar) have two
    batteries — an internal fixed cell and a hot-swappable external bay battery.
    Both are tracked individually so degradation on either one is reported
    correctly rather than masked by the other.

    Sources tried in order (mirrors the FullCharge function priority):
      1. Lenovo_Battery (root\Lenovo) — richest data, preferred when SIF present
      2. BatteryFullChargedCapacity + BatteryStaticData (root\wmi ACPI fallback)

    Returns a PSCustomObject with:
      Batteries      : array of per-battery results (Index, BatteryID,
                       Severity, Classification, HealthPercent)
      WorstSeverity  : highest Severity across all batteries
      SummaryLine    : pre-formatted summary string for Show-Header
      BatteryCount   : total number of batteries detected
      Available      : $true if health data was found for at least one battery
    #>
    if ($script:BatteryAlert) { return $script:BatteryAlert }

    $result = [PSCustomObject]@{
        Batteries     = @()
        WorstSeverity = 0
        SummaryLine   = ""
        BatteryCount  = 0
        Available     = $false
    }

    # ── Source 1: Lenovo_Battery ─────────────────────────────────────────
    if ((Test-LenovoNamespace) -and (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Battery")) {
        try {
            $lbBatteries = @(Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Battery -ErrorAction Stop)
            if ($lbBatteries -and $lbBatteries.Count -gt 0) {
                $index = 0
                foreach ($lb in $lbBatteries) {
                    $batteryID = Get-SafeWmiProperty -Object $lb -PropertyName "BatteryID"
                    $lbDesign  = Get-SafeWmiProperty -Object $lb -PropertyName "DesignCapacity"
                    $lbFull    = Get-SafeWmiProperty -Object $lb -PropertyName "FullChargeCapacity"
                    $lbCycles  = Get-SafeWmiProperty -Object $lb -PropertyName "CycleCount"
                    $mfr       = Get-SafeWmiProperty -Object $lb -PropertyName "Manufacturer"

                    $dcStr = ($lbDesign -replace '[^0-9,\.]','') -replace ',','.'
                    $fcStr = ($lbFull   -replace '[^0-9,\.]','') -replace ',','.'
                    [double]$dcNum = 0; [double]$fcNum = 0
                    $healthPct = 0
                    if ([double]::TryParse($dcStr, [System.Globalization.NumberStyles]::Any,
                            [System.Globalization.CultureInfo]::InvariantCulture, [ref]$dcNum) -and
                        [double]::TryParse($fcStr, [System.Globalization.NumberStyles]::Any,
                            [System.Globalization.CultureInfo]::InvariantCulture, [ref]$fcNum) -and
                        $dcNum -gt 0) {
                        $healthPct = [math]::Round(($fcNum / $dcNum) * 100, 2)
                    }

                    $c = Get-BatteryClassification `
                        -PrecomputedHealthPercent $healthPct `
                        -CycleCount               $lbCycles `
                        -Manufacturer             $(if ($mfr -and $mfr -ne "Unavailable") { $mfr } else { "Unknown" })

                    $result.Batteries += [PSCustomObject]@{
                        Index          = $index
                        BatteryID      = $batteryID
                        Severity       = $c.Severity
                        Classification = $c.Classification
                        HealthPercent  = $healthPct
                    }

                    if ($c.Severity -gt $result.WorstSeverity) {
                        $result.WorstSeverity = $c.Severity
                    }

                    $index++
                }

                if ($result.Batteries.Count -gt 0) {
                    $result.BatteryCount = $result.Batteries.Count
                    $result.Available    = $true
                    $script:BatteryAlert = $result
                    $script:BatteryAlert = Set-BatteryAlertSummary $result
                    return $script:BatteryAlert
                }
            }
        } catch { Log-Error "root\Lenovo" "Lenovo_Battery" $_ }
    }

    # ── Source 2: ACPI BatteryFullChargedCapacity ────────────────────────
    try {
        $batteries = @(Get-WmiObject -Namespace root\wmi -Class BatteryFullChargedCapacity -ErrorAction SilentlyContinue)
        if ($batteries -and $batteries.Count -gt 0) {
            $index = 0
            foreach ($bat in $batteries) {
                $fc  = Get-SafeWmiProperty -Object $bat -PropertyName "FullChargedCapacity"
                $dc  = Get-DesignCapacity -Index $index
                $mfr = Get-BatteryManufacturer -Index $index

                $c = Get-BatteryClassification `
                    -DesignCapacity     $dc `
                    -FullChargeCapacity $fc `
                    -CycleCount         $null `
                    -Manufacturer       $(if ($mfr) { $mfr } else { "Unknown" })

                $result.Batteries += [PSCustomObject]@{
                    Index          = $index
                    BatteryID      = "Battery $index"
                    Severity       = $c.Severity
                    Classification = $c.Classification
                    HealthPercent  = $c.HealthPercent
                }

                if ($c.Severity -gt $result.WorstSeverity) {
                    $result.WorstSeverity = $c.Severity
                }

                $index++
            }

            if ($result.Batteries.Count -gt 0) {
                $result.BatteryCount = $result.Batteries.Count
                $result.Available    = $true
            }
        }
    } catch { Log-Error "root\wmi" "BatteryFullChargedCapacity" $_ }

    $script:BatteryAlert = Set-BatteryAlertSummary $result
    return $script:BatteryAlert
}


function Set-BatteryAlertSummary {
    <#
    .SYNOPSIS
    Builds the summary line for Show-Header from the per-battery results array.

    .DESCRIPTION
    Single battery  : "Battery 0: Good (91%)"
    Dual battery    : "Battery 0: Good (91%)  |  Battery 1: Poor (52%)"
    Any count       : each battery appended with " | " separator

    Only batteries with Severity >= 1 are coloured in the header — the summary
    string itself is plain text; colouring is applied by Show-Header per token.
    #>
    param([object]$AlertState)

    if (-not $AlertState.Available -or $AlertState.Batteries.Count -eq 0) {
        $AlertState.SummaryLine = ""
        return $AlertState
    }

    $parts = @()
    foreach ($b in $AlertState.Batteries) {
        $label = if ($b.BatteryID -and $b.BatteryID -ne "Unavailable") {
            $b.BatteryID
        } else {
            "Battery $($b.Index)"
        }
        $parts += "$label`: $($b.Classification) ($($b.HealthPercent)%)"
    }

    $AlertState.SummaryLine = $parts -join "  |  "
    return $AlertState
}


function Get-DesignCapacity {
    <#
    .SYNOPSIS
    Retrieves battery design capacity using multiple fallback sources.
    Returns the design capacity as a string, or $null if not found.

    Sources tried in order:
      1. BatteryStaticData via Get-WmiObject (MUST use WmiObject - CimInstance fails on this class)
      2. powercfg /batteryreport /XML (most reliable universal fallback)
    #>
    param([int]$Index = 0)

    # Source 1: BatteryStaticData - MUST use Get-WmiObject, Get-CimInstance throws generic failure on this class
    try {
        $staticItems = @(Get-WmiObject -Namespace root\wmi -Class BatteryStaticData -ErrorAction SilentlyContinue)
        if ($staticItems -and $Index -lt $staticItems.Count) {
            $val = $staticItems[$Index].DesignedCapacity
            if ($null -ne $val -and $val -gt 0) {
                return [string]$val
            }
        }
    } catch {}

    # Source 2: powercfg /batteryreport /XML
    try {
        $xmlPath = Join-Path $env:TEMP "battery_tmp_$PID.xml"
        $null = & powercfg /batteryreport /XML /OUTPUT $xmlPath 2>$null
        if (Test-Path $xmlPath) {
            [xml]$report = Get-Content $xmlPath -ErrorAction SilentlyContinue
            Remove-Item $xmlPath -Force -ErrorAction SilentlyContinue
            $batteries = $report.BatteryReport.Batteries.Battery
            # batteries may be single object or array
            if ($batteries) {
                $batArray = @($batteries)
                if ($Index -lt $batArray.Count) {
                    $val = $batArray[$Index].DesignCapacity
                    if ($val -and [int64]$val -gt 0) {
                        return [string]$val
                    }
                }
            }
        }
    } catch {}

    return $null
}


function Get-BatteryManufacturer {
    <#
    .SYNOPSIS
    Retrieves battery manufacturer using multiple fallback sources.
    Returns the manufacturer string, or $null if not found.

    Sources tried in order:
      1. BatteryStaticData.ManufactureName via Get-WmiObject (MUST use WmiObject - CimInstance fails on this class)
      2. Win32_Battery.Manufacturer via Get-CimInstance (widely available fallback)
    #>
    param([int]$Index = 0)

    # Source 1: BatteryStaticData - MUST use Get-WmiObject
    try {
        $staticItems = @(Get-WmiObject -Namespace root\wmi -Class BatteryStaticData -ErrorAction SilentlyContinue)
        if ($staticItems -and $Index -lt $staticItems.Count) {
            $val = $staticItems[$Index].ManufactureName
            if ($val -and $val.Trim() -ne "") {
                return $val.Trim()
            }
        }
    } catch {}

    # Source 2: Win32_Battery.Manufacturer
    try {
        $win32Items = @(Get-CimInstance -CimSession $script:CimSession -ClassName Win32_Battery -ErrorAction SilentlyContinue)
        if ($win32Items -and $Index -lt $win32Items.Count) {
            $val = $win32Items[$Index].Manufacturer
            if ($val -and $val.Trim() -ne "") {
                return $val.Trim()
            }
        }
    } catch {}

    return $null
}


function BatteryStaticData {
    Show-Header
    Write-Host "[ Battery Static Data - root\wmi ]"
    Write-Host ""

    try {
        if (-not (Test-WmiClass -Namespace "root\wmi" -ClassName "BatteryStaticData")) {
            Write-Host "BatteryStaticData class not available on this system." -ForegroundColor Yellow
            Read-Host "Press ENTER"
            return
        }

        $batteries = @(Get-WmiObject -Namespace root\wmi -Class BatteryStaticData -ErrorAction SilentlyContinue)

        if (-not $batteries -or $batteries.Count -eq 0) {
            Write-Host "No batteries found." -ForegroundColor Yellow
        }
        else {
            $index = 0
            foreach ($bat in $batteries) {
                try {
                    $deviceID = Get-SafeWmiProperty -Object $bat -PropertyName "DeviceName"
                    $manufacturer = Get-SafeWmiProperty -Object $bat -PropertyName "ManufactureName"
                    $serial = Get-SafeWmiProperty -Object $bat -PropertyName "SerialNumber"
                    $designCapacity = Get-SafeWmiProperty -Object $bat -PropertyName "DesignedCapacity"

                    Write-Host "Battery #: $deviceID"
                    Write-Host ("-" * 50)
                    Write-Host "Manufacturer         : $manufacturer"
                    Write-Host "Serial Number        : $serial"
                    Write-Host "Designed Capacity    : $designCapacity"
                    
                    Write-Host ""
                    $index++
                }
                catch {
                    Log-BatteryError "root\wmi" "BatteryStaticData" $_ $index $($bat.DeviceName) $null
                    Write-Host "Battery processing failed." -ForegroundColor Red
                    Write-Host ""
                    $index++
                }
            }
        }
    }
    catch {
        Log-Error "root\wmi" "BatteryStaticData" $_
        Write-Host "Failed to query battery information." -ForegroundColor Red
    }

    # ── Battery Replacement Safety Warning ───────────────────────────────────
    Write-Host "[ Replacement Safety Warning ]" -ForegroundColor Yellow
    Write-Host ("-" * 50) -ForegroundColor DarkGray
    Write-Host "EN  " -ForegroundColor Cyan -NoNewline
    Write-Host "Replace with same type only. Use of another battery"
    Write-Host "    may present a risk of fire or explosion."
    Write-Host "    PLEASE REFER TO USER MANUAL OR FOLLOW LOCAL ORDINANCES AND/OR REGULATIONS FOR DISPOSAL"
    Write-Host ""
    Write-Host "FR  " -ForegroundColor Cyan -NoNewline
    Write-Host "Remplacer par le même type uniquement. L'utilisation"
    Write-Host "    d'un autre type peut provoquer un incendie ou une explosion."
    Write-Host "    Mettre au rebut les batteries usagées selon les ordonnances et réglementations locales."
    Write-Host ""
    Write-Host "ID  " -ForegroundColor Cyan -NoNewline
    Write-Host "Ganti hanya dengan jenis yang sama. Penggunaan baterai"
    Write-Host "    lain dapat menimbulkan risiko kebakaran atau ledakan."
    Write-Host "    Buang baterai bekas sesuai peraturan dan ketentuan setempat."
    Write-Host ("-" * 50) -ForegroundColor DarkGray
    Write-Host ""

    Read-Host "Press ENTER"
}


function LenovoEC {
    Show-Header
    Write-Host "[ Lenovo EC - Lenovo_Odometer ]"
    Write-Host ""

    if (-not (Test-LenovoNamespace)) {
        Get-LenovoNamespaceUnavailableMessage -Feature "battery cycle count and EC data"
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    try {
        $odo = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction Stop
        $cycles = ([string]$odo.Battery_cycles -replace '\D','')

        Write-Host "Cycle Count : $cycles"
        Write-Host "Shock Events: $($odo.Shock_events)"
        Write-Host "Thermal     : $($odo.Thermal_events)"
    }
    catch {
        Log-Error "root\Lenovo" "Lenovo_Odometer" $_
        Write-Host "Lenovo_Odometer not accessible." -ForegroundColor Red
    }

    # -- Battery Temperatures (Lenovo_Battery) -----------------------------------
    # Lenovo_Battery exposes a Temperature property per battery pack.
    # The raw value varies by firmware version and locale:
    #   "28"    plain integer (most common)
    #   "28.5"  decimal with period
    #   "28,5"  decimal with locale comma
    #   "28 C"  integer with unit suffix
    #   "285"   tenths-of-a-degree encoding (divide by 10)
    # Lenovo_Battery carries no timestamp - the value reflects
    # whatever the EC last wrote to the WMI data block.
    #
    # Colour tiers:
    #   <=40 C  Normal    White
    #   41-50 C Warning   Yellow
    #   51-60 C Elevated  Red
    #   >60 C   Critical  Red
    Write-Host ""
    Write-Host "[ Battery Temperatures - Lenovo_Battery ]"
    if (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Battery") {
        try {
            $lbBatteries = @(Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Battery -ErrorAction Stop)
            if ($lbBatteries -and $lbBatteries.Count -gt 0) {
                foreach ($lb in $lbBatteries) {
                    $batteryID = Get-SafeWmiProperty -Object $lb -PropertyName "BatteryID"
                    $tempRaw   = Get-SafeWmiProperty -Object $lb -PropertyName "Temperature"
                    $label     = if ($batteryID -and $batteryID -ne "Unavailable") { $batteryID } else { "Battery" }

                    $tempNum = $null
                    if ($tempRaw -and $tempRaw -ne "Unavailable") {
                        $tempStripped = (([string]$tempRaw) -replace '[^0-9,\.]','') -replace ',','.'
                        [double]$parsed = 0
                        if ($tempStripped -ne "" -and [double]::TryParse($tempStripped,
                                [System.Globalization.NumberStyles]::Any,
                                [System.Globalization.CultureInfo]::InvariantCulture, [ref]$parsed)) {
                            if ($parsed -ge 200 -and ([string]$tempRaw) -notmatch '[Cc]') {
                                $parsed = [math]::Round($parsed / 10, 1)
                            }
                            $tempNum = $parsed
                        }
                    }

                    if ($null -ne $tempNum) {
                        $ts = Get-ThermalState -TempC $tempNum
                        Write-Host "  $label`:" -ForegroundColor DarkGray
                        Format-ThermalBlock -ThermalState $ts -Indent "    " `
                            -InlinePrefix "    $label`: "
                    }
                    else {
                        Write-Host "  $label`: $tempRaw"
                    }
                }
            }
            else {
                Write-Host "  No batteries returned by Lenovo_Battery." -ForegroundColor Yellow
            }
        }
        catch {
            Log-Error "root\Lenovo" "Lenovo_Battery" $_
            Write-Host "  Lenovo_Battery not accessible." -ForegroundColor Red
        }
    }
    else {
        Write-Host "  Lenovo_Battery class not available." -ForegroundColor Yellow
    }

    Read-Host "Press ENTER"
}


function FullCharge {
    Show-Header
    Write-Host "[ Battery Information ]"
    Write-Host ""

    # ── Source priority ──────────────────────────────────────────────────
    # Lenovo_Battery (root\Lenovo) is tried first. It is available on systems
    # with SIF installed and exposes the full set of Lenovo battery properties:
    # identity, health classification, charge state, electrical readings, and
    # firmware metadata in one class.
    #
    # If Lenovo_Battery is unavailable (SIF not installed, older firmware, or
    # non-Lenovo battery controller), the function falls back to the original
    # ACPI-based BatteryFullChargedCapacity path which works on any Windows system.

    $usedLenovoBattery = $false

    if ((Test-LenovoNamespace) -and (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Battery")) {
        try {
            $lbBatteries = @(Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Battery -ErrorAction Stop)

            if ($lbBatteries -and $lbBatteries.Count -gt 0) {
                $usedLenovoBattery = $true
                Write-Host "Source: Lenovo_Battery (root\Lenovo)" -ForegroundColor DarkGray
                Write-Host ""

                $index = 0
                foreach ($lb in $lbBatteries) {
                    try {
                        Write-Host "Battery #: $($lb.BatteryID)"
                        Write-Host ("=" * 50)

                        # ── Identity ─────────────────────────────────────────
                        Write-Host "[ Identity ]"
                        Write-Host "  Manufacturer         : $(Get-SafeWmiProperty -Object $lb -PropertyName 'Manufacturer')"
                        Write-Host "  FRU Part Number      : $(Get-SafeWmiProperty -Object $lb -PropertyName 'FRUPartNumber')"
                        Write-Host "  Barcode              : $(Get-SafeWmiProperty -Object $lb -PropertyName 'BarCode')"
                        Write-Host "  Device Chemistry     : $(Get-SafeWmiProperty -Object $lb -PropertyName 'DeviceChemistry')"
                        Write-Host "  Firmware Version     : $(Get-SafeWmiProperty -Object $lb -PropertyName 'FirmwareVersion')"
                        Write-Host "  Manufacture Date     : $(Get-SafeWmiProperty -Object $lb -PropertyName 'ManufactureDate')"
                        Write-Host "  First Use Date       : $(Get-SafeWmiProperty -Object $lb -PropertyName 'FirstUseDate')"
                        Write-Host ""

                        # ── Health ───────────────────────────────────────────
                        Write-Host "[ Health ]"
                        $lbHealth     = Get-SafeWmiProperty -Object $lb -PropertyName "BatteryHealth"
                        $lbCondition  = Get-SafeWmiProperty -Object $lb -PropertyName "Condition"
                        $lbCycles     = Get-SafeWmiProperty -Object $lb -PropertyName "CycleCount"
                        $lbDesign     = Get-SafeWmiProperty -Object $lb -PropertyName "DesignCapacity"
                        $lbFull       = Get-SafeWmiProperty -Object $lb -PropertyName "FullChargeCapacity"

                        $healthColor = switch -Wildcard ($lbHealth.ToString().ToLower()) {
                            "green"  { "Green"   }
                            "yellow" { "Yellow"  }
                            "red"    { "Red"     }
                            default  { "White"   }
                        }

                        Write-Host "  Battery Health       : " -NoNewline
                        Write-Host $lbHealth -ForegroundColor $healthColor
                        Write-Host "  Condition            : $lbCondition"
                        Write-Host "  Cycle Count          : $lbCycles"
                        Write-Host "  Design Capacity      : $lbDesign"
                        Write-Host "  Full Charge Capacity : $lbFull"
                        Write-Host "  Design Voltage       : $(Get-SafeWmiProperty -Object $lb -PropertyName 'DesignVoltage')"

                        # Calculate numeric health % if both capacity values are parseable
                        # Lenovo_Battery reports capacity as strings like "39,96Wh" — strip non-numeric
                        $healthPct = 0
                        $dcStr = ($lbDesign  -replace '[^0-9,\.]','') -replace ',','.'
                        $fcStr = ($lbFull    -replace '[^0-9,\.]','') -replace ',','.'
                        [double]$dcNum = 0
                        [double]$fcNum = 0
                        if ([double]::TryParse($dcStr, [System.Globalization.NumberStyles]::Any,
                                [System.Globalization.CultureInfo]::InvariantCulture, [ref]$dcNum) -and
                            [double]::TryParse($fcStr, [System.Globalization.NumberStyles]::Any,
                                [System.Globalization.CultureInfo]::InvariantCulture, [ref]$fcNum) -and
                            $dcNum -gt 0) {
                            $healthPct = [math]::Round(($fcNum / $dcNum) * 100, 2)
                            Write-Host "  Health %             : " -NoNewline
                            Write-Host "$healthPct%" -ForegroundColor $(if ($healthPct -ge 80) { "Green" } elseif ($healthPct -ge 60) { "Cyan" } elseif ($healthPct -ge 40) { "Yellow" } elseif ($healthPct -ge 20) { "Magenta" } else { "Red" })
                        }
                        Write-Host ""

                        # ── Charge State ─────────────────────────────────────
                        Write-Host "[ Charge State ]"
                        $lbStatus  = Get-SafeWmiProperty -Object $lb -PropertyName "Status"
                        $statusColor = switch -Wildcard ($lbStatus.ToString().ToLower()) {
                            "charging"     { "Green"  }
                            "discharging"  { "Yellow" }
                            "idle"         { "Cyan"   }
                            default        { "White"  }
                        }
                        Write-Host "  Status               : " -NoNewline
                        Write-Host $lbStatus -ForegroundColor $statusColor
                        Write-Host "  Remaining Capacity   : $(Get-SafeWmiProperty -Object $lb -PropertyName 'RemainingCapacity')"
                        Write-Host "  Remaining Percentage : $(Get-SafeWmiProperty -Object $lb -PropertyName 'RemainingPercentage')"
                        Write-Host "  Remaining Time       : $(Get-SafeWmiProperty -Object $lb -PropertyName 'RemainingTime')"
                        Write-Host "  Charge Completion    : $(Get-SafeWmiProperty -Object $lb -PropertyName 'ChargeCompletionTime')"
                        Write-Host "  Adapter              : $(Get-SafeWmiProperty -Object $lb -PropertyName 'Adapter')"
                        Write-Host ""

                        # ── Electrical ───────────────────────────────────────
                        Write-Host "[ Electrical ]"
                        Write-Host "  Voltage              : $(Get-SafeWmiProperty -Object $lb -PropertyName 'Voltage')"
                        Write-Host "  Wattage              : $(Get-SafeWmiProperty -Object $lb -PropertyName 'Wattage')"

                        # Temperature - the raw value from Lenovo_Battery varies by firmware
                        # version and locale. Observed formats include:
                        #   "28"    plain integer (most common)
                        #   "28.5"  decimal with period
                        #   "28,5"  decimal with locale comma
                        #   "28 C"  integer with unit suffix
                        #   "285"   tenths-of-a-degree encoding (divide by 10)
                        # Lenovo_Battery carries no timestamp - the value reflects
                        # whatever the EC last wrote to the WMI data block.
                        #
                        # Colour tiers:
                        #   <=40 C  Normal    White
                        #   41-50 C Warning   Yellow
                        #   51-60 C Elevated  Red
                        #   >60 C   Critical  Red
                        $tempRaw = Get-SafeWmiProperty -Object $lb -PropertyName "Temperature"
                        $tempNum = $null
                        if ($tempRaw -and $tempRaw -ne "Unavailable") {
                            $tempStripped = (([string]$tempRaw) -replace '[^0-9,\.]','') -replace ',','.'
                            [double]$parsed = 0
                            if ($tempStripped -ne "" -and [double]::TryParse($tempStripped,
                                    [System.Globalization.NumberStyles]::Any,
                                    [System.Globalization.CultureInfo]::InvariantCulture, [ref]$parsed)) {
                                if ($parsed -ge 200 -and ([string]$tempRaw) -notmatch '[Cc]') {
                                    $parsed = [math]::Round($parsed / 10, 1)
                                }
                                $tempNum = $parsed
                            }
                        }
                        if ($null -ne $tempNum) {
                            $ts = Get-ThermalState -TempC $tempNum
                            Format-ThermalBlock -ThermalState $ts -Indent "  " `
                                -InlinePrefix "  Temperature          : "
                        }
                        else {
                            Write-Host "  Temperature          : $tempRaw"
                        }
                        Write-Host ""

                        # ── Classification ───────────────────────────────────
                        # Feed Lenovo_Battery data into the shared classification
                        # engine so severity, genuineness, and alert flags are
                        # consistent with the rest of the script.
                        $mfr = Get-SafeWmiProperty -Object $lb -PropertyName "Manufacturer"
                        $classification = Get-BatteryClassification `
                            -PrecomputedHealthPercent $healthPct `
                            -CycleCount               $lbCycles `
                            -Manufacturer             $(if ($mfr -and $mfr -ne "Unavailable") { $mfr } else { "Unknown" })

                        $severityColor = switch ($classification.Severity) {
                            0 { "Green" }; 1 { "Cyan" }; 2 { "Yellow" }; 3 { "Magenta" }; 4 { "Red" }
                            default { "White" }
                        }

                        Write-Host "[ Classification ]"
                        Format-BatteryHealthLine `
                            -HealthPercent    $healthPct `
                            -Classification   $classification.Classification `
                            -ClassificationMsg $classification.Message `
                            -Severity         $classification.Severity `
                            -BatteryLabel     "" `
                            -Indent           "  "

                        if ($classification.FailureFlag) {
                            Write-Host "  ALERT: Battery replacement needed immediately!" -ForegroundColor Red
                        }

                        Write-Host ""
                        $index++
                    }
                    catch {
                        Log-BatteryError "root\Lenovo" "Lenovo_Battery" $_ $index $($lb.BatteryID) $null
                        Write-Host "Battery #: $index - FAILED" -ForegroundColor Red
                        Write-Host ""
                        $index++
                    }
                }
            }
        }
        catch {
            Log-Error "root\Lenovo" "Lenovo_Battery" $_
            Write-Host "Lenovo_Battery query failed — falling back to ACPI source." -ForegroundColor Yellow
            Write-Host ""
        }
    }

    # ── ACPI fallback ────────────────────────────────────────────────────
    # Used when Lenovo_Battery is unavailable: SIF not installed, older
    # firmware, or the Lenovo_Battery query above failed.
    if (-not $usedLenovoBattery) {
        try {
            if (-not (Test-WmiClass -Namespace "root\wmi" -ClassName "BatteryFullChargedCapacity")) {
                Write-Host "Neither Lenovo_Battery nor BatteryFullChargedCapacity is available." -ForegroundColor Yellow
                Write-Host "Install Lenovo SIF drivers for full battery data." -ForegroundColor Yellow
                Read-Host "Press ENTER"
                return
            }

            $batteries = @(Get-WmiObject -Namespace root\wmi -Class BatteryFullChargedCapacity -ErrorAction SilentlyContinue)

            if (-not $batteries -or $batteries.Count -eq 0) {
                Write-Host "No battery capacity data found." -ForegroundColor Yellow
            }
            else {
                Write-Host "Source: BatteryFullChargedCapacity (root\wmi) — ACPI fallback" -ForegroundColor DarkGray
                Write-Host ""

                $index = 0
                foreach ($bat in $batteries) {
                    try {
                        $FullCharge     = Get-SafeWmiProperty -Object $bat -PropertyName "FullChargedCapacity"
                        $DesignCapValue = Get-DesignCapacity -Index $index
                        $Manufacturer   = Get-BatteryManufacturer -Index $index

                        $DesignCap = if ($DesignCapValue) { $DesignCapValue } else { "Unavailable" }
                        $Health    = "Unavailable"

                        [int64]$fc = 0
                        [int64]$dc = 0
                        if ($null -ne $DesignCapValue -and
                            [int64]::TryParse($FullCharge.ToString(), [ref]$fc) -and
                            [int64]::TryParse($DesignCapValue.ToString(), [ref]$dc) -and
                            $dc -gt 0) {
                            $Health = [math]::Round(($fc / $dc) * 100, 2)
                        }

                        Write-Host "Battery #: $index"
                        Write-Host ("-" * 50)
                        Write-Host "Instance Name        : $($bat.InstanceName)"
                        Write-Host "Manufacturer         : $(if ($Manufacturer) { $Manufacturer } else { "Unknown" })"
                        Write-Host "Full Charge Capacity : $FullCharge mWh"
                        Write-Host "Design Capacity      : $DesignCap mWh"
                        Write-Host "Health %             : $Health"

                        $classification = Get-BatteryClassification `
                            -DesignCapacity     $DesignCapValue `
                            -FullChargeCapacity $FullCharge `
                            -CycleCount         $null `
                            -Manufacturer       $(if ($Manufacturer) { $Manufacturer } else { "Unknown" })

                        $severityColor = switch ($classification.Severity) {
                            0 { "Green" }; 1 { "Cyan" }; 2 { "Yellow" }; 3 { "Magenta" }; 4 { "Red" }
                            default { "White" }
                        }

                        Format-BatteryHealthLine `
                            -HealthPercent    $([double]$Health) `
                            -Classification   $classification.Classification `
                            -ClassificationMsg $classification.Message `
                            -Severity         $classification.Severity `
                            -BatteryLabel     "" `
                            -Indent           ""

                        if ($classification.FailureFlag) {
                            Write-Host "ALERT: Battery replacement needed immediately!" -ForegroundColor Red
                        }

                        Write-Host ""
                        $index++
                    }
                    catch {
                        Log-BatteryError "root\wmi" "BatteryFullChargedCapacity" $_ $index $($bat.InstanceName) $null
                        Write-Host "Battery #: $index - FAILED" -ForegroundColor Red
                        Write-Host ""
                        $index++
                    }
                }
            }
        }
        catch {
            Log-Error "root\wmi" "BatteryFullChargedCapacity" $_
            Write-Host "ACPI battery data unavailable." -ForegroundColor Yellow
        }
    }

    Read-Host "Press ENTER"
}


function ComprehensiveBatteryAnalysis {
    Show-Header
    Write-Host "[ Comprehensive Battery Analysis ]"
    Write-Host ""

    $hasLenovoData = $false
    $hasACPIData = $false
    $cycles = 0

    # Try to get Lenovo cycle data
    # Requires Lenovo System Interface Foundation (SIF) to be installed.
    # SIF registers the root\Lenovo namespace; without it this block is skipped
    # and the analysis proceeds with ACPI-only capacity data.
    if (Test-LenovoNamespace) {
        try {
            $odo = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction Stop
            $cycles = ([string]$odo.Battery_cycles -replace '\D','')
            $hasLenovoData = $true
            
            Write-Host "[ Lenovo EC Data ]"
            Write-Host "Cycle Count : $cycles"
            Write-Host "Shock Events: $($odo.Shock_events)"
            Write-Host "Thermal     : $($odo.Thermal_events)"
            Write-Host ""
        }
        catch {
            Log-Error "root\Lenovo" "Lenovo_Odometer" $_
            Write-Host "Lenovo cycle data unavailable." -ForegroundColor Yellow
            Write-Host ""
        }
    }
    else {
        # root\Lenovo namespace missing — show device-aware explanation.
        # ACPI capacity data will still be shown below if available.
        Write-Host "[ Lenovo EC Data ]" -ForegroundColor Yellow
        Get-LenovoNamespaceUnavailableMessage -Feature "battery cycle count and EC data"
        Write-Host ""
    }

    # Try to get ACPI battery capacity data
    if (Test-WmiClass -Namespace "root\wmi" -ClassName "BatteryFullChargedCapacity") {
        try {
            $batteries = @(Get-WmiObject -Namespace root\wmi -Class BatteryFullChargedCapacity -ErrorAction SilentlyContinue)

            if ($batteries -and $batteries.Count -gt 0) {
                $hasACPIData = $true
                Write-Host "[ ACPI Battery Capacity Data ]"
                Write-Host ""

                $index = 0
                foreach ($bat in $batteries) {
                    try {
                        $FullCharge = Get-SafeWmiProperty -Object $bat -PropertyName "FullChargedCapacity"
                        
                        # Get design capacity and manufacturer via multi-source helpers
                        $DesignCapValue = Get-DesignCapacity -Index $index
                        $Manufacturer   = Get-BatteryManufacturer -Index $index
                        
                        $DesignCap = if ($DesignCapValue) { $DesignCapValue } else { "Unavailable" }
                        
                        Write-Host "Battery #: $index"
                        Write-Host ("-" * 50)
                        Write-Host "Instance Name        : $($bat.InstanceName)"
                        Write-Host "Manufacturer         : $(if ($Manufacturer) { $Manufacturer } else { "Unknown" })"
                        Write-Host "Full Charge Capacity : $FullCharge"
                        Write-Host "Design Capacity      : $DesignCap"
                        
                        # Get comprehensive classification with cycle data
                        $classification = Get-BatteryClassification -DesignCapacity $DesignCapValue -FullChargeCapacity $FullCharge -CycleCount $cycles -Manufacturer $(if ($Manufacturer) { $Manufacturer } else { "Unknown" })
                        
                        Write-Host ""
                        Write-Host "[ Battery Health Classification ]"
                        
                        $severityColor = switch ($classification.Severity) {
                             0 { "Green" }
                            1 { "Cyan" }
                            2 { "Yellow" }
                            3 { "Magenta" }
                            4 { "Red" }
                            default { "White" }
                        }
                        
                        Write-Host "Health Percentage    : " -NoNewline
                        Write-Host "$($classification.HealthPercent)%" -ForegroundColor $severityColor
                        
                        Format-BatteryHealthLine `
                            -HealthPercent    $classification.HealthPercent `
                            -Classification   $classification.Classification `
                            -ClassificationMsg $classification.Message `
                            -Severity         $classification.Severity `
                            -Indent           ""
                        
                        if ($classification.FailureFlag) {
                            Write-Host "ALERT: Battery replacement needed immediately!" -ForegroundColor Red
                        }
                        
                        Write-Host ""
                        $index++
                    }
                    catch {
                        Log-BatteryError "root\wmi" "BatteryFullChargedCapacity" $_ $index $($bat.InstanceName) $null
                        Write-Host "Battery #: $index - Analysis failed" -ForegroundColor Red
                        Write-Host ""
                        $index++
                    }
                }
            }
            else {
                Write-Host "No ACPI battery capacity data available." -ForegroundColor Yellow
                Write-Host ""
            }
        }
        catch {
            Log-Error "root\wmi" "BatteryFullChargedCapacity" $_
            Write-Host "ACPI battery data unavailable." -ForegroundColor Yellow
            Write-Host ""
        }
    }

    # Try Win32_Battery as fallback
    if (-not $hasACPIData) {
        try {
            $batteries = @(Get-CimInstance -CimSession $script:CimSession -ClassName Win32_Battery -ErrorAction SilentlyContinue)

            if ($batteries -and $batteries.Count -gt 0) {
                Write-Host "[ Windows Battery (Fallback) ]"
                Write-Host ""

                foreach ($bat in $batteries) {
                    try {
                        $percent = Get-SafeWmiProperty -Object $bat -PropertyName "EstimatedChargeRemaining"
                        $deviceID = Get-SafeWmiProperty -Object $bat -PropertyName "DeviceID"
                        $manufacturer = Get-SafeWmiProperty -Object $bat -PropertyName "Manufacturer"
                        $status = Get-SafeWmiProperty -Object $bat -PropertyName "Status"

                        Write-Host "Battery #: $deviceID"
                        Write-Host "Estimated Charge : $percent %"
                        
                        $classification = Get-BatteryClassification -DesignCapacity $null -FullChargeCapacity $percent -CycleCount $cycles -BatteryStatus $status -Manufacturer $manufacturer
                        
                        $severityColor = switch ($classification.Severity) {
                             0 { "Green" }
                            1 { "Cyan" }
                            2 { "Yellow" }
                            3 { "Magenta" }
                            4 { "Red" }
                            default { "White" }
                        }
                        
                        Write-Host "Classification     : " -NoNewline
                        Write-Host $classification.Classification -ForegroundColor $severityColor
                        Write-Host "Battery Status      : $status"
                        
                        
                        Write-Host ""
                    }
                    catch {
                        Log-BatteryError "root\cimv2" "Win32_Battery" $_ $null $($bat.DeviceID) $null
                        Write-Host "Battery analysis failed." -ForegroundColor Red
                        Write-Host ""
                    }
                }
            }
        }
        catch {
            Log-Error "root\cimv2" "Win32_Battery" $_
            Write-Host "No battery data available from any source." -ForegroundColor Red
        }
    }
    
    if (-not $hasLenovoData -and -not $hasACPIData) {
        Write-Host "Unable to retrieve comprehensive battery data." -ForegroundColor Yellow
        Write-Host ""
        Write-Host "This requires:" -ForegroundColor Yellow
        Write-Host "  • Lenovo WMI provider (for cycle data)" -ForegroundColor Yellow
        Write-Host "  • ACPI battery support (for capacity data)" -ForegroundColor Yellow
    }

    Read-Host "Press ENTER"
}

