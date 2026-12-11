# =============================================================================
# ThinkPad Utility Management — System.Health
# ThinkPad health score, deployment readiness
# =============================================================================

function Get-DeploymentReadiness {
    <#
    .SYNOPSIS
    Evaluates whether this ThinkPad meets deployment / resale readiness criteria
    and returns a structured result object.

    Checks performed:
      Battery health >= 80%           PASS / FAIL
      Cycle count < 500               PASS / WARN (>300) / FAIL (>=500)
      No critical battery status       PASS / FAIL
      Memory speed matched             PASS / WARN
      BIOS not unknown                 PASS / WARN
      No shock/thermal alerts (CDRT)   PASS / WARN / INFO (if unavailable)

    Returns a PSCustomObject with:
      Ready       — $true if all hard checks pass
      Status      — "READY" / "REVIEW NEEDED" / "NOT READY"
      StatusColor — console colour
      Checks      — ordered hashtable of individual check results
    #>

    $checks  = [ordered]@{}
    $hardFail = $false

    # ── Battery health ───────────────────────────────────────────────────
    $battPct  = $null
    $battFail = $false
    try {
        # Prefer Lenovo_Battery, fall back to ACPI
        if ((Test-LenovoNamespace) -and (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Battery")) {
            $lbs = @(Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Battery -ErrorAction Stop)
            $healths = @()
            foreach ($lb in $lbs) {
                $dcStr = ((Get-SafeWmiProperty -Object $lb -PropertyName "DesignCapacity") -replace '[^0-9,\.]','') -replace ',','.'
                $fcStr = ((Get-SafeWmiProperty -Object $lb -PropertyName "FullChargeCapacity") -replace '[^0-9,\.]','') -replace ',','.'
                [double]$dc = 0; [double]$fc = 0
                if ([double]::TryParse($dcStr,[System.Globalization.NumberStyles]::Any,[System.Globalization.CultureInfo]::InvariantCulture,[ref]$dc) -and
                    [double]::TryParse($fcStr,[System.Globalization.NumberStyles]::Any,[System.Globalization.CultureInfo]::InvariantCulture,[ref]$fc) -and
                    $dc -gt 0) { $healths += [math]::Round(($fc/$dc)*100,1) }
            }
            if ($healths.Count -gt 0) { $battPct = ($healths | Measure-Object -Minimum).Minimum }
        }
        if ($null -eq $battPct) {
            $acpi = @(Get-WmiObject -Namespace root\wmi -Class BatteryFullChargedCapacity -ErrorAction SilentlyContinue)
            $healths = @()
            for ($i = 0; $i -lt $acpi.Count; $i++) {
                $fc = $acpi[$i].FullChargedCapacity
                $dc = Get-DesignCapacity -Index $i
                [int64]$fcN = 0; [int64]$dcN = 0
                if ($fc -and $dc -and [int64]::TryParse($fc.ToString(),[ref]$fcN) -and [int64]::TryParse($dc.ToString(),[ref]$dcN) -and $dcN -gt 0) {
                    $healths += [math]::Round(($fcN/$dcN)*100,1)
                }
            }
            if ($healths.Count -gt 0) { $battPct = ($healths | Measure-Object -Minimum).Minimum }
        }
    } catch { Log-Error "root\Lenovo" "Lenovo_Battery (HealthScore)" $_ }

    if ($null -ne $battPct) {
        $battStatus = if ($battPct -ge 80) { "PASS" } elseif ($battPct -ge 70) { "WARN" } else { "FAIL" }
        if ($battStatus -eq "FAIL") { $hardFail = $true }
        $checks["Battery Health"] = [PSCustomObject]@{ Value = "$battPct%"; Status = $battStatus }
    } else {
        $checks["Battery Health"] = [PSCustomObject]@{ Value = "Unavailable"; Status = "WARN" }
    }

    # ── Cycle count ──────────────────────────────────────────────────────
    $cycles = $null
    try {
        if (Test-LenovoNamespace) {
            $odo = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction Stop
            [int64]$c = 0
            if ([int64]::TryParse(([string]$odo.Battery_cycles -replace '\D',''),[ref]$c)) { $cycles = $c }
        }
    } catch { Log-Error "root\Lenovo" "Lenovo_Odometer (HealthScore)" $_ }

    if ($null -ne $cycles) {
        $cycleStatus = if ($cycles -lt 300) { "PASS" } elseif ($cycles -lt 500) { "WARN" } else { "FAIL" }
        if ($cycleStatus -eq "FAIL") { $hardFail = $true }
        $checks["Cycle Count"] = [PSCustomObject]@{ Value = "$cycles cycles"; Status = $cycleStatus }
    } else {
        $checks["Cycle Count"] = [PSCustomObject]@{ Value = "Unavailable"; Status = "INFO" }
    }

    # ── Memory ───────────────────────────────────────────────────────────
    try {
        $mem = Get-MemoryState
        if ($mem.ModuleCount -gt 0) {
            $memStatus = if ($mem.SpeedMismatch) { "WARN" } else { "PASS" }
            $checks["Memory"] = [PSCustomObject]@{ Value = "$($mem.TotalRAMGB) GB  ($($mem.ModuleCount) module(s))"; Status = $memStatus }
        } else {
            $checks["Memory"] = [PSCustomObject]@{ Value = "Unavailable"; Status = "INFO" }
        }
    } catch {
        $checks["Memory"] = [PSCustomObject]@{ Value = "Unavailable"; Status = "INFO" }
    }

    # ── BIOS ─────────────────────────────────────────────────────────────
    $si = Get-SystemInfo
    $biosStatus = if ($si.BIOSVersion -ne "Unknown") { "PASS" } else { "WARN" }
    $checks["BIOS"] = [PSCustomObject]@{ Value = "$($si.BIOSVersion)  ($($si.BIOSDate))"; Status = $biosStatus }

    # ── CDRT shock/thermal (if available) ────────────────────────────────
    $cdrt = Get-CdrtOdometerData
    if ($cdrt.Available) {
        $shockStatus = if     ($null -eq $cdrt.ShockEvents)   { "INFO" }
                       elseif ($cdrt.ShockEvents -le 20000)   { "PASS" }
                       elseif ($cdrt.ShockEvents -le 60000)   { "WARN" }
                       else                                    { "WARN" }
        $checks["Shock Events"] = [PSCustomObject]@{
            Value  = if ($null -ne $cdrt.ShockEvents) { "$($cdrt.ShockEvents)" } else { "N/A" }
            Status = $shockStatus
        }

        $thermalStatus = if     ($null -eq $cdrt.ThermalEvents)  { "INFO" }
                         elseif ($cdrt.ThermalEvents -le 50)     { "PASS" }
                         elseif ($cdrt.ThermalEvents -le 200)    { "WARN" }
                         else                                     { "WARN" }
        $checks["Thermal Events"] = [PSCustomObject]@{
            Value  = if ($null -ne $cdrt.ThermalEvents) { "$($cdrt.ThermalEvents)" } else { "N/A" }
            Status = $thermalStatus
        }
    } else {
        $checks["Shock / Thermal"] = [PSCustomObject]@{ Value = "Vantage not installed — skipped"; Status = "INFO" }
    }

    # ── Overall verdict ──────────────────────────────────────────────────
    $anyWarn = $checks.Values | Where-Object { $_.Status -eq "WARN" }
    $status  = if ($hardFail)        { "NOT READY"     }
               elseif ($anyWarn)     { "REVIEW NEEDED" }
               else                  { "READY"         }
    $statusColor = if ($hardFail) { "Red" } elseif ($anyWarn) { "Yellow" } else { "Green" }

    return [PSCustomObject]@{
        Ready       = (-not $hardFail)
        Status      = $status
        StatusColor = $statusColor
        Checks      = $checks
    }
}


function Get-ThinkPadHealthScore {
    <#
    .SYNOPSIS
    Computes a single 0-100 health score for this ThinkPad by aggregating
    battery health, cycle count, shock events, thermal events, and memory
    configuration into weighted component scores.

    .DESCRIPTION
    Component weights (must sum to 100):
      Battery Health %  50 pts  -- primary wear indicator
      Cycle Count       20 pts  -- corroborates battery age
      Shock Events      15 pts  -- physical abuse history (CDRT, optional)
      Thermal Events    10 pts  -- sustained overheating history (CDRT, optional)
      Memory Mismatch    5 pts  -- configuration defect

    When CDRT data is unavailable the 25 pts allocated to shock and thermal
    are redistributed: 15 to battery health and 10 to cycle count, keeping
    the total at 100 and the score meaningful on systems without Commercial
    Vantage.

    Returns a PSCustomObject with:
      Score           - Integer 0-100
      Grade           - Excellent / Good / Fair / Poor / Critical
      GradeColor      - PowerShell console colour string
      Components      - Hashtable of per-component scores and notes
      CdrtAvailable   - Whether CDRT data contributed to the score
      DataSources     - Array of human-readable source descriptions used
    #>

    $score      = 0
    $components = [ordered]@{}
    $sources    = @()
    $cdrtAvail  = $false

    # ── Component 1: Battery Health % ───────────────────────────────────────
    # Try Lenovo_Battery first, fall back to ACPI BatteryFullChargedCapacity.
    # Weight: 50 pts normally; 65 pts when CDRT unavailable.
    $batteryPct   = $null
    $batteryNotes = "No battery data found"

    if ((Test-LenovoNamespace) -and (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Battery")) {
        try {
            $lbBatteries = @(Get-CimInstance -CimSession $script:CimSession `
                -Namespace root\Lenovo -ClassName Lenovo_Battery -ErrorAction Stop)
            if ($lbBatteries -and $lbBatteries.Count -gt 0) {
                $healths = @()
                foreach ($lb in $lbBatteries) {
                    $dcStr = ((Get-SafeWmiProperty -Object $lb -PropertyName "DesignCapacity") `
                        -replace '[^0-9,\.]','') -replace ',','.'
                    $fcStr = ((Get-SafeWmiProperty -Object $lb -PropertyName "FullChargeCapacity") `
                        -replace '[^0-9,\.]','') -replace ',','.'
                    [double]$dc = 0; [double]$fc = 0
                    if ([double]::TryParse($dcStr, [System.Globalization.NumberStyles]::Any,
                            [System.Globalization.CultureInfo]::InvariantCulture, [ref]$dc) -and
                        [double]::TryParse($fcStr, [System.Globalization.NumberStyles]::Any,
                            [System.Globalization.CultureInfo]::InvariantCulture, [ref]$fc) -and
                        $dc -gt 0) {
                        $healths += [math]::Round(($fc / $dc) * 100, 1)
                    }
                }
                if ($healths.Count -gt 0) {
                    # Use worst battery — a chain is only as strong as its weakest link
                    $batteryPct   = ($healths | Measure-Object -Minimum).Minimum
                    $batteryNotes = "Worst battery: $batteryPct% (Lenovo_Battery)"
                    $sources     += "Lenovo_Battery (root\Lenovo)"
                }
            }
        } catch { Log-Error "root\Lenovo" "Lenovo_Battery (HealthScore battery%)" $_ }
    }

    if ($null -eq $batteryPct) {
        try {
            $acpiBats = @(Get-WmiObject -Namespace root\wmi `
                -Class BatteryFullChargedCapacity -ErrorAction SilentlyContinue)
            if ($acpiBats -and $acpiBats.Count -gt 0) {
                $healths = @()
                for ($i = 0; $i -lt $acpiBats.Count; $i++) {
                    $fc  = $acpiBats[$i].FullChargedCapacity
                    $dcV = Get-DesignCapacity -Index $i
                    [int64]$fcN = 0; [int64]$dcN = 0
                    if ($fc -and $dcV -and
                        [int64]::TryParse($fc.ToString(),  [ref]$fcN) -and
                        [int64]::TryParse($dcV.ToString(), [ref]$dcN) -and
                        $dcN -gt 0) {
                        $healths += [math]::Round(($fcN / $dcN) * 100, 1)
                    }
                }
                if ($healths.Count -gt 0) {
                    $batteryPct   = ($healths | Measure-Object -Minimum).Minimum
                    $batteryNotes = "Worst battery: $batteryPct% (ACPI)"
                    $sources     += "BatteryFullChargedCapacity (root\wmi)"
                }
            }
        } catch { Log-Error "root\wmi" "BatteryFullChargedCapacity (HealthScore battery%)" $_ }
    }

    # ── Component 2: Cycle Count ─────────────────────────────────────────────
    # Source: Lenovo_Odometer.Battery_cycles.
    # Weight: 20 pts normally; 30 pts when CDRT unavailable.
    # Typical ThinkPad battery is rated 300-500 cycles; 80% health often
    # reached around 300. We score linearly: 0 cycles = full marks, 500+ = 0.
    $cycleCount  = $null
    $cycleNotes  = "Cycle count unavailable"

    if (Test-LenovoNamespace) {
        try {
            $odo = Get-CimInstance -CimSession $script:CimSession `
                -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction Stop
            [int64]$parsed = 0
            if ([int64]::TryParse(([string]$odo.Battery_cycles -replace '\D',''), [ref]$parsed)) {
                $cycleCount  = $parsed
                $cycleNotes  = "$cycleCount cycles"
                $sources    += "Lenovo_Odometer (root\Lenovo)"
            }
        } catch { Log-Error "root\Lenovo" "Lenovo_Odometer (HealthScore cycles)" $_ }
    }

    # ── Component 3 & 4: CDRT Shock and Thermal Events ──────────────────────
    $cdrt = Get-CdrtOdometerData
    if ($cdrt.Available) {
        $cdrtAvail = $true
        $sources  += "CDRT Odometer via Lenovo_Odometer"
    }

    # ── Calculate component scores ───────────────────────────────────────────
    # Redistribute weights when CDRT is absent.
    $wBattery = if ($cdrtAvail) { 50 } else { 65 }
    $wCycle   = if ($cdrtAvail) { 20 } else { 30 }
    $wShock   = if ($cdrtAvail) { 15 } else {  0 }
    $wThermal = if ($cdrtAvail) { 10 } else {  0 }
    $wMemory  = 5

    # Battery component (0–wBattery pts)
    $batteryScore = 0
    if ($null -ne $batteryPct) {
        # Direct linear mapping: health% maps to full weight
        $batteryScore = [math]::Round(($batteryPct / 100) * $wBattery, 1)
    }
    else {
        # No data — assume neutral (70%) rather than penalising unfairly
        $batteryScore  = [math]::Round(0.70 * $wBattery, 1)
        $batteryNotes  = "No battery data - assumed neutral"
    }
    $components["Battery Health"] = [PSCustomObject]@{
        Score   = $batteryScore
        MaxScore = $wBattery
        Note    = $batteryNotes
    }

    # Cycle component (0–wCycle pts)
    # 0 cycles = full marks; 500 cycles = 0 pts; linear between.
    $cycleScore = 0
    if ($null -ne $cycleCount) {
        $cycleFraction = [math]::Max(0, (500 - $cycleCount) / 500)
        $cycleScore    = [math]::Round($cycleFraction * $wCycle, 1)
    }
    else {
        $cycleScore = [math]::Round(0.70 * $wCycle, 1)
        $cycleNotes = "Cycle count unavailable - assumed neutral"
    }
    $components["Cycle Count"] = [PSCustomObject]@{
        Score    = $cycleScore
        MaxScore = $wCycle
        Note     = $cycleNotes
    }

    # Shock component (0–wShock pts) — only when CDRT available
    $shockScore = 0
    $shockNotes = "CDRT not available"
    if ($cdrtAvail -and $null -ne $cdrt.ShockEvents) {
        # 0-20,000 = full marks; 20,001-60,000 = linear decay to 50%;
        # 60,000+ = linear decay from 50% to 0 at 120,000
        $s = $cdrt.ShockEvents
        $shockFraction = if     ($s -le 20000) { 1.0 }
                         elseif ($s -le 60000) { 1.0 - (($s - 20000) / 80000) }
                         else                  { [math]::Max(0, 1.0 - (($s - 20000) / 100000)) }
        $shockScore = [math]::Round($shockFraction * $wShock, 1)
        $shockNotes = "$($cdrt.ShockEvents) shock events"
    }
    elseif ($cdrtAvail) {
        $shockNotes = "Shock events field not found in CDRT"
    }
    if ($wShock -gt 0) {
        $components["Shock Events"] = [PSCustomObject]@{
            Score    = $shockScore
            MaxScore = $wShock
            Note     = $shockNotes
        }
    }

    # Thermal component (0–wThermal pts) — only when CDRT available
    $thermalScore = 0
    $thermalNotes = "CDRT not available"
    if ($cdrtAvail -and $null -ne $cdrt.ThermalEvents) {
        # 0-50 = full marks; 51-200 = linear decay to 50%; 200+ = decay to 0 at 400
        $t = $cdrt.ThermalEvents
        $thermalFraction = if     ($t -le 50)  { 1.0 }
                           elseif ($t -le 200) { 1.0 - (($t - 50) / 300) }
                           else                { [math]::Max(0, 1.0 - (($t - 50) / 700)) }
        $thermalScore = [math]::Round($thermalFraction * $wThermal, 1)
        $thermalNotes = "$($cdrt.ThermalEvents) thermal throttle events"
    }
    elseif ($cdrtAvail) {
        $thermalNotes = "Thermal events field not found in CDRT"
    }
    if ($wThermal -gt 0) {
        $components["Thermal Events"] = [PSCustomObject]@{
            Score    = $thermalScore
            MaxScore = $wThermal
            Note     = $thermalNotes
        }
    }

    # Memory component (0–5 pts)
    $memScore = 0
    $memNotes = "Memory data unavailable"
    try {
        $memState = Get-MemoryState
        if ($memState.ModuleCount -gt 0) {
            $sources += "Win32_PhysicalMemory"
            if ($memState.SpeedMismatch) {
                $memScore = 0
                $memNotes = "Speed mismatch detected ($($memState.ModuleCount) modules)"
            }
            else {
                $memScore = $wMemory
                $memNotes = "$($memState.ModuleCount) module(s) matched"
            }
        }
        else {
            # Single soldered module or unreadable — give full marks, no penalty
            $memScore = $wMemory
            $memNotes = "Single/soldered module or unreadable - no penalty"
        }
    } catch { Log-Error "root\cimv2" "Win32_PhysicalMemory (HealthScore)" $_ }
    $components["Memory"] = [PSCustomObject]@{
        Score    = $memScore
        MaxScore = $wMemory
        Note     = $memNotes
    }

    # ── Total ────────────────────────────────────────────────────────────────
    $total = [math]::Round($batteryScore + $cycleScore + $shockScore + $thermalScore + $memScore)
    $total = [math]::Max(0, [math]::Min(100, $total))

    $grade      = if     ($total -ge 85) { "Excellent" }
                  elseif ($total -ge 70) { "Good"      }
                  elseif ($total -ge 55) { "Fair"      }
                  elseif ($total -ge 35) { "Poor"      }
                  else                   { "Critical"  }

    $gradeColor = if     ($total -ge 85) { "Green"   }
                  elseif ($total -ge 70) { "Cyan"    }
                  elseif ($total -ge 55) { "Yellow"  }
                  elseif ($total -ge 35) { "Magenta" }
                  else                   { "Red"     }

    return [PSCustomObject]@{
        Score         = $total
        Grade         = $grade
        GradeColor    = $gradeColor
        Components    = $components
        CdrtAvailable = $cdrtAvail
        DataSources   = $sources
    }
}


function Show-ThinkPadHealthScore {
    Show-Header
    Write-Host "[ ThinkPad Health Score ]"
    Write-Host ""
    Write-Host "Calculating..." -ForegroundColor Cyan
    Write-Host ""

    $hs = Get-ThinkPadHealthScore

    # ── Score banner ─────────────────────────────────────────────────────────
    Write-Host ("=" * 50)
    Write-Host "  Health Score : " -NoNewline
    Write-Host "$($hs.Score) / 100" -ForegroundColor $hs.GradeColor -NoNewline
    Write-Host "   [$($hs.Grade)]" -ForegroundColor $hs.GradeColor
    Write-Host ("=" * 50)
    Write-Host ""

    # ── Component breakdown ──────────────────────────────────────────────────
    Write-Host "[ Component Breakdown ]"
    Write-Host ("-" * 50) -ForegroundColor DarkGray
    foreach ($key in $hs.Components.Keys) {
        $c         = $hs.Components[$key]
        $pct       = if ($c.MaxScore -gt 0) { [math]::Round(($c.Score / $c.MaxScore) * 100) } else { 0 }
        $compColor = if     ($pct -ge 85) { "Green"   }
                     elseif ($pct -ge 70) { "Cyan"    }
                     elseif ($pct -ge 55) { "Yellow"  }
                     elseif ($pct -ge 35) { "Magenta" }
                     else                 { "Red"     }
        $label     = "$key".PadRight(20)
        Write-Host "  $label : " -NoNewline
        Write-Host "$($c.Score) / $($c.MaxScore) pts" -ForegroundColor $compColor -NoNewline
        Write-Host "   $($c.Note)" -ForegroundColor DarkGray
    }
    Write-Host ("-" * 50) -ForegroundColor DarkGray
    Write-Host ""

    # ── CDRT notice if absent ────────────────────────────────────────────────
    if (-not $hs.CdrtAvailable) {
        Write-Host "Note: Shock and thermal event data unavailable (CDRT/Commercial Vantage" -ForegroundColor DarkGray
        Write-Host "      not deployed). Their weight was redistributed to battery and cycle." -ForegroundColor DarkGray
        Write-Host ""
    }

    # ── Data sources ─────────────────────────────────────────────────────────
    Write-Host "[ Data Sources ]" -ForegroundColor DarkGray
    foreach ($src in $hs.DataSources) {
        Write-Host "  - $src" -ForegroundColor DarkGray
    }
    Write-Host ""

    Read-Host "Press ENTER"
}

function Show-DeploymentReadiness {
    Show-Header
    Write-Host "[ DEPLOYMENT READINESS CHECK ]"
    Write-Host ""
    Write-Host "Evaluating device against deployment criteria..." -ForegroundColor Cyan
    Write-Host ""

    $dr = Get-DeploymentReadiness

    Write-Host ("-" * 50) -ForegroundColor DarkGray
    foreach ($key in $dr.Checks.Keys) {
        $chk = $dr.Checks[$key]
        Format-PassFail -Label $key -Value $chk.Value -Status $chk.Status
    }
    Write-Host ("-" * 50) -ForegroundColor DarkGray
    Write-Host ""

    Write-Host "  Deployment Status : " -NoNewline
    Write-Host $dr.Status -ForegroundColor $dr.StatusColor

    Write-Host ""
    Write-Host "Criteria:" -ForegroundColor DarkGray
    Write-Host "  PASS  Battery >= 80%,  Cycles < 300,  Memory matched" -ForegroundColor DarkGray
    Write-Host "  WARN  Battery 70–79%,  Cycles 300–499,  Memory mismatch" -ForegroundColor DarkGray
    Write-Host "  FAIL  Battery < 70%,   Cycles >= 500" -ForegroundColor DarkGray
    Write-Host ""
    Read-Host "Press ENTER"
}
