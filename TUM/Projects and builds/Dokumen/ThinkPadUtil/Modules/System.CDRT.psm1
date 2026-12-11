# =============================================================================
# ThinkPad Utility Management — System.CDRT
# CDRT odometer — CPU uptime, shock events, thermal events via Lenovo_Odometer
# =============================================================================

function Get-CdrtOdometerData {
    <#
    .SYNOPSIS
    Queries the CDRT Odometer fields from Lenovo_Odometer in root\Lenovo.

    .DESCRIPTION
    The CDRT solution extends Lenovo_Odometer with additional properties that
    track the cumulative hardware life story of the ThinkPad beyond what the
    base SIF Odometer exposes:

      CPU_uptime       - Total cumulative minutes the CPU has been active.
                         The raw WMI value is in minutes; this function converts
                         it to hours and exposes both values on the result object.
      Shock_events     - Cumulative count of accelerometer events that exceeded
                         the CDRT vibration threshold. This includes minor bumps,
                         desk impacts, and bag movement in addition to actual drops.
                         High counts are normal for a well-travelled machine.
      Thermal_events   - Number of times the system reached a critical temperature
                         and throttled the CPU.

    Property name casing may vary between firmware and CDRT versions. This


    function probes both common variants (CPU_uptime / cpu_uptime) and falls
    back gracefully if a property is absent.

    Returns a PSCustomObject with:
      CpuUptimeMinutes - Raw WMI value in minutes, or $null if unavailable
      CpuUptimeHours   - CpuUptimeMinutes / 60 (rounded), or $null if unavailable
      ShockEvents      - Numeric value, or $null if unavailable
      ThermalEvents   - Numeric value, or $null if unavailable
      RawObject       - The full WMI object for caller inspection
      Available       - $true if the class was queried successfully
      UnavailableReason - Populated when Available is $false
    #>

    $result = [PSCustomObject]@{
        CpuUptimeMinutes  = $null
        CpuUptimeHours    = $null
        ShockEvents       = $null
        ThermalEvents     = $null
        RawObject         = $null
        Available         = $false
        UnavailableReason = ""
    }

    if (-not (Test-LenovoNamespace)) {
        $result.UnavailableReason = "root\Lenovo namespace not available. SIF is not installed."
        return $result
    }

    if (-not (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Odometer")) {
        $result.UnavailableReason = "Lenovo_Odometer class not found in root\Lenovo."
        return $result
    }

    try {
        $odo = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction Stop
        $result.RawObject = $odo
        $result.Available = $true

        # CPU uptime — probe both known property name variants
        foreach ($propName in @("CPU_uptime", "cpu_uptime", "CPUUptime")) {
            try {
                $val = $odo.$propName
                if ($null -ne $val) {
                    [int64]$parsed = 0
                    if ([int64]::TryParse(($val -replace '\D',''), [ref]$parsed)) {
                        # Raw WMI value is in minutes. Store both the
                        # raw minutes and the derived hours so callers can
                        # display either without re-dividing.
                        $result.CpuUptimeMinutes = $parsed
                        $result.CpuUptimeHours   = [math]::Round($parsed / 60, 1)
                        break
                    }
                }
            } catch {}
        }

        # Shock events
        foreach ($propName in @("Shock_events", "shock_events", "ShockEvents")) {
            try {
                $val = $odo.$propName
                if ($null -ne $val) {
                    [int64]$parsed = 0
                    if ([int64]::TryParse(($val -replace '\D',''), [ref]$parsed)) {
                        $result.ShockEvents = $parsed
                        break
                    }
                }
            } catch {}
        }

        # Thermal events
        foreach ($propName in @("Thermal_events", "thermal_events", "ThermalEvents")) {
            try {
                $val = $odo.$propName
                if ($null -ne $val) {
                    [int64]$parsed = 0
                    if ([int64]::TryParse(($val -replace '\D',''), [ref]$parsed)) {
                        $result.ThermalEvents = $parsed
                        break
                    }
                }
            } catch {}
        }

        # If CPU uptime is still null, the CDRT MOF was not deployed —
        # SIF Odometer is present but the CDRT extension fields are missing
        if ($null -eq $result.CpuUptimeMinutes -and $null -eq $result.ShockEvents -and $null -eq $result.ThermalEvents) {
            $result.Available         = $false
            $result.UnavailableReason = "Lenovo_Odometer exists but CDRT fields (CPU_uptime, Shock_events, Thermal_events) were not found. Commercial Vantage may not be installed or the CDRT MOF has not been deployed."
        }
    }
    catch {
        Log-Error "root\Lenovo" "Lenovo_Odometer (CDRT)" $_
        $result.Available         = $false
        $result.UnavailableReason = "Query failed: $($_.Exception.Message)"
    }

    return $result
}


function Show-CdrtOdometer {
    Show-Header
    Write-Host "[ CDRT Odometer - ThinkPad Life Story ]"
    Write-Host ""

    # ── Prerequisite: root\Lenovo namespace (SIF) ────────────────────────
    if (-not (Test-LenovoNamespace)) {
        Get-LenovoNamespaceUnavailableMessage -Feature "the CDRT Odometer"
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    # ── Check Commercial Vantage ─────────────────────────────────────────
    $cvInstalled = Test-CommercialVantage
    if (-not $cvInstalled) {
        Write-Host "Lenovo Commercial Vantage is not detected on this system." -ForegroundColor Yellow
        Write-Host ""
        Write-Host "What is the CDRT Odometer?" -ForegroundColor Cyan
        Write-Host "The Commercial Deployment Readiness Tool (CDRT) Odometer is deployed"
        Write-Host "by Lenovo Commercial Vantage. It registers custom WMI classes that"
        Write-Host "record the cumulative hardware life story of your ThinkPad, tracking:"
        Write-Host "  - CPU Uptime      : Total hours the CPU has been active"
        Write-Host "  - Shock Events    : Accelerometer events above the CDRT vibration threshold"
        Write-Host "  - Thermal Events  : Times the CPU throttled due to critical temperature"
        Write-Host ""
        Write-Host "This data is valuable for enterprise asset management and pre-owned" 
        Write-Host "ThinkPad evaluation."
        Write-Host ""
        Write-Host "How to get Lenovo Commercial Vantage:" -ForegroundColor Cyan
        Write-Host "  - Microsoft Store: search 'Lenovo Commercial Vantage'"
        Write-Host "  - support.lenovo.com -> Drivers & Software"
        Write-Host "  - Enterprise: deploy via SCCM or MDM using the Lenovo CDRT package"
        Write-Host ""
        Write-Host "Note: Commercial Vantage is intended for business/enterprise ThinkPads." -ForegroundColor DarkGray
        Write-Host "Consumer models may use Lenovo Vantage instead, which does not" -ForegroundColor DarkGray
        Write-Host "include the CDRT Odometer." -ForegroundColor DarkGray
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    # ── Query CDRT data ──────────────────────────────────────────────────
    Write-Host "Querying CDRT Odometer data..." -ForegroundColor Cyan
    Write-Host ""

    $cdrt = Get-CdrtOdometerData

    if (-not $cdrt.Available) {
        Write-Host "CDRT Odometer data unavailable." -ForegroundColor Yellow
        Write-Host ""
        Write-Host "Reason: $($cdrt.UnavailableReason)" -ForegroundColor DarkGray
        Write-Host ""
        Write-Host "Commercial Vantage was detected on this system, but the CDRT" -ForegroundColor Yellow
        Write-Host "Odometer fields were not found in Lenovo_Odometer." -ForegroundColor Yellow
        Write-Host ""
        Write-Host "This can occur when:" -ForegroundColor Yellow
        Write-Host "  - Commercial Vantage is installed but the CDRT MOF has not been deployed"
        Write-Host "  - The CDRT package requires a separate deployment via SCCM/MDM"
        Write-Host "  - This ThinkPad model predates CDRT Odometer support"
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    Write-Host "[ ThinkPad Life Story ]"
    Write-Host ("-" * 50)

    # CPU Uptime
    # Raw WMI value is in minutes. Convert to hours and days for display.
    Write-Host "CPU Uptime             : " -NoNewline
    if ($null -ne $cdrt.CpuUptimeMinutes) {
        $totalHours = [math]::Round($cdrt.CpuUptimeMinutes / 60, 1)
        $days       = [math]::Floor($totalHours / 24)
        $hrs        = [math]::Round($totalHours % 24, 1)
        Write-Host "$($cdrt.CpuUptimeMinutes) min  (~$totalHours hours / $days days, $hrs hrs)" -ForegroundColor Cyan
    } else {
        Write-Host "Unavailable" -ForegroundColor Yellow
    }
    Write-Host ("-" * 50) -ForegroundColor DarkGray

    # Shock Events
    # The CDRT accelerometer threshold is sensitive — counts include minor bumps,
    # vibrations, and bag movement, not just actual drops.
    # Realistic lifetime ranges for ThinkPads:
    #   Mostly desk use     :   500 -  3,000
    #   Normal portable use :  5,000 - 20,000
    #   Heavy travel        : 20,000 - 60,000
    # Thresholds:
    #   0-20,000   Green  - Normal (desk to regular portable use)
    #   20,001-60,000 Yellow - Heavy travel, worth noting
    #   60,000+    Red    - Unusually high, inspect for damage history
    Write-Host "Shock Events           : " -NoNewline
    if ($null -ne $cdrt.ShockEvents) {
        $shockColor = if     ($cdrt.ShockEvents -le 20000) { "Green"  }
                      elseif ($cdrt.ShockEvents -le 60000) { "Yellow" }
                      else                                  { "Red"    }
        $shockLabel = if     ($cdrt.ShockEvents -le 20000) { "Normal" }
                      elseif ($cdrt.ShockEvents -le 60000) { "Heavy travel range" }
                      else                                  { "Unusually high - inspect for damage history" }
        Write-Host "$($cdrt.ShockEvents)  ($shockLabel)" -ForegroundColor $shockColor
        Write-Host "  Note: Counts accelerometer events above the CDRT vibration threshold." -ForegroundColor DarkGray
        Write-Host "        Includes minor bumps and movement — not only actual drops." -ForegroundColor DarkGray
    } else {
        Write-Host "Unavailable" -ForegroundColor Yellow
    }
    Write-Host ("-" * 50) -ForegroundColor DarkGray

    # Thermal Events
    # Thresholds are calibrated to lifetime count, not to zero-tolerance:
    #   0-50   Green  - Normal across any lifespan
    #   51-200 Yellow - Moderate, worth monitoring
    #   200+   Red    - Frequent throttling, investigate cooling
    Write-Host "Thermal Events         : " -NoNewline
    if ($null -ne $cdrt.ThermalEvents) {
        $thermalColor = if     ($cdrt.ThermalEvents -le 50)  { "Green"  }
                        elseif ($cdrt.ThermalEvents -le 200) { "Yellow" }
                        else                                  { "Red"    }
        $thermalLabel = if     ($cdrt.ThermalEvents -le 50)  { "Normal" }
                        elseif ($cdrt.ThermalEvents -le 200) { "Moderate - monitor cooling" }
                        else                                  { "Frequent throttling - investigate cooling" }
        Write-Host "$($cdrt.ThermalEvents)  ($thermalLabel)" -ForegroundColor $thermalColor
        Write-Host "  Note: Each event represents a CPU throttle due to critical temperature." -ForegroundColor DarkGray
        if ($null -ne $cdrt.CpuUptimeMinutes -and $cdrt.CpuUptimeMinutes -ge 10080) {
            # 10080 min = 7 days minimum — below this, uptime is session-level
            # and annualising it produces meaningless inflated rates
            $uptimeYears = $cdrt.CpuUptimeMinutes / 525600
            $ratePerYear = [math]::Round($cdrt.ThermalEvents / $uptimeYears, 1)
            Write-Host "  Rate   : ~$ratePerYear events/year over $([math]::Round($uptimeYears, 1)) years of CPU uptime" -ForegroundColor DarkGray
        } elseif ($null -ne $cdrt.CpuUptimeMinutes) {
            Write-Host "  Rate   : Insufficient runtime data for rate calculation" -ForegroundColor DarkGray
        }
    } else {
        Write-Host "Unavailable" -ForegroundColor Yellow
    }

    Write-Host ""
    Write-Host "Source: CDRT Odometer via Lenovo_Odometer (root\Lenovo)" -ForegroundColor DarkGray
    Write-Host "Data reflects cumulative lifetime counts since CDRT deployment." -ForegroundColor DarkGray
    Write-Host ""
    Read-Host "Press ENTER"
}

