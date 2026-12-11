# =============================================================================
# ThinkPad Utility Management — Battery.Trend
# Battery trend logging, capacity history, age estimation, health trend display
# =============================================================================

function Get-TrendLogInterval {
    <#
    .SYNOPSIS
    Returns the user-configured trend log interval as a TimeSpan.
    On first run, prompts the user to set it and saves to config.json.
    Falls back to prompting again if the config is missing or corrupt.
    #>
    $configPath = Get-LenovoConfigPath
    $defaultTs  = [TimeSpan]::FromHours(24)

    # Try to load existing config
    if (Test-Path $configPath) {
        try {
            $cfg = Get-Content $configPath -Raw | ConvertFrom-Json
            if ($cfg.TrendLogInterval) {
                $ts = [TimeSpan]::Zero
                if ([TimeSpan]::TryParse($cfg.TrendLogInterval, [ref]$ts)) {
                    return $ts
                }
            }
        } catch {}
    }

    # First run or corrupt — prompt user
    Write-Host ""
    Write-Host "===============================================" -ForegroundColor Cyan
    Write-Host "  BATTERY TREND LOG — FIRST-TIME SETUP"        -ForegroundColor Cyan
    Write-Host "===============================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "  How often should the script log a battery snapshot?" -ForegroundColor White
    Write-Host "  Enter an interval in HH:MM:SS format."              -ForegroundColor DarkGray
    Write-Host "  Examples:  24:00:00  (once a day)"                  -ForegroundColor DarkGray
    Write-Host "             12:00:00  (twice a day)"                 -ForegroundColor DarkGray
    Write-Host "             06:00:00  (every 6 hours)"               -ForegroundColor DarkGray
    Write-Host ""

    while ($true) {
        $rawInput = (Read-Host "  Interval [HH:MM:SS]").Trim()
        if ([string]::IsNullOrWhiteSpace($rawInput)) {
            Write-Host "  Using default: 24:00:00" -ForegroundColor DarkGray
            $ts = $defaultTs
            break
        }
        $ts = [TimeSpan]::Zero
        if ([TimeSpan]::TryParse($rawInput, [ref]$ts) -and $ts.TotalMinutes -ge 1) {
            break
        }
        Write-Host "  Invalid format — please enter HH:MM:SS (minimum 00:01:00)." -ForegroundColor Red
    }

    Set-TrendLogInterval -Interval $ts
    return $ts
}


function Set-TrendLogInterval {
    param([TimeSpan]$Interval)

    $configPath = Get-LenovoConfigPath
    $configDir  = Split-Path $configPath

    if (-not (Test-Path $configDir)) {
        New-Item -ItemType Directory -Path $configDir -Force | Out-Null
    }

    # Merge with existing config so other keys are preserved
    $cfg = [ordered]@{}
    if (Test-Path $configPath) {
        try {
            $existing = Get-Content $configPath -Raw | ConvertFrom-Json
            foreach ($prop in $existing.PSObject.Properties) {
                $cfg[$prop.Name] = $prop.Value
            }
        } catch {}
    }

    $cfg["TrendLogInterval"] = $Interval.ToString("hh\:mm\:ss")
    $cfg | ConvertTo-Json -Depth 5 | Set-Content $configPath -Encoding UTF8

    # Invalidate the in-memory cache so Write-BatteryTrendLog picks up the new value
    $script:CachedLogInterval = $null
}


function Write-BatteryTrendLog {
    <#
    .SYNOPSIS
    Appends a battery health snapshot to the persistent trend log CSV.

    .DESCRIPTION
    Called silently on every script run after Get-BatteryAlertState has
    populated $script:BatteryAlert. Writes one row per battery per run to:
      $env:LOCALAPPDATA\LenovoUtility\battery_trend.csv

    Columns: Timestamp, BatteryIndex, BatteryID, FullCharge, DesignCapacity,
             HealthPct, CycleCount

    Duplicate suppression: if the most recent entry for a given BatteryIndex
    was written within the user-configured interval (stored in config.json),
    the row is skipped — so rapid successive runs (e.g. testing) don't inflate
    the log. The interval is set on first run and adjustable from the trend view.
    #>

    try {
        $logDir  = Join-Path $env:LOCALAPPDATA "LenovoUtility"
        $logPath = Join-Path $logDir "battery_trend.csv"

        if (-not (Test-Path $logDir)) {
            New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        }

        # Load existing rows for duplicate suppression
        $existing = @()
        if (Test-Path $logPath) {
            try {
                $raw = @(Import-Csv $logPath)
                # Row-level schema validation — discard any row missing required columns.
                # Protects against partial writes (script crash mid-append) and manual edits.
                $existing = @($raw | Where-Object {
                    $_.Timestamp -and $_.BatteryIndex -ne $null -and
                    $_.FullCharge -and $_.DesignCapacity -and $_.HealthPct
                })
            } catch {}
        }

        $now = Get-Date

        # Cache interval in script scope — avoids re-reading config.json on every
        # run. Invalidated automatically when Set-TrendLogInterval writes a new value.
        if (-not $script:CachedLogInterval) {
            $script:CachedLogInterval = Get-TrendLogInterval
        }
        $logInterval = $script:CachedLogInterval

        # Early exit — check all batteries against the interval BEFORE firing any
        # WMI queries. If every battery was logged recently, skip all WMI work.
        if ($existing.Count -gt 0) {
            $batteryIndices = $existing | Select-Object -ExpandProperty BatteryIndex -Unique
            $allRecent = $true
            foreach ($bi in $batteryIndices) {
                $recentCheck = $existing |
                    Where-Object { $_.BatteryIndex -eq $bi } |
                    Sort-Object { [datetime]::Parse($_.Timestamp) } |
                    Select-Object -Last 1
                if ($recentCheck) {
                    try {
                        $lastT = [datetime]::Parse($recentCheck.Timestamp)
                        if (($now - $lastT) -ge ($logInterval - [TimeSpan]::FromMinutes(5))) {
                            $allRecent = $false
                            break
                        }
                    } catch { $allRecent = $false; break }
                } else { $allRecent = $false; break }
            }
            if ($allRecent) { return }
        }

        # Collect per-battery data from ACPI (always available, source-agnostic)
        $acpiBatteries = @(Get-WmiObject -Namespace root\wmi -Class BatteryFullChargedCapacity -ErrorAction SilentlyContinue)

        # Also try Lenovo_Battery for cycle count
        $lbBatteries = @()
        if ((Test-LenovoNamespace) -and (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Battery")) {
            try {
                $lbBatteries = @(Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Battery -ErrorAction SilentlyContinue)
            } catch {}
        }

        # Fallback cycle count from Lenovo_Odometer
        $odoObj = $null
        if ($lbBatteries.Count -eq 0 -and (Test-LenovoNamespace) -and (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Odometer")) {
            try {
                $odoObj = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction SilentlyContinue
            } catch {}
        }

        $newRows = @()

        for ($i = 0; $i -lt $acpiBatteries.Count; $i++) {
            try {
                # ── Per-battery duplicate check — before any property reads ──
                # Skip WMI property access entirely if this battery was logged recently.
                $recentEntry = $existing |
                    Where-Object { $_.BatteryIndex -eq $i } |
                    Sort-Object { [datetime]::Parse($_.Timestamp) } |
                    Select-Object -Last 1

                if ($recentEntry) {
                    try {
                        $lastTime = [datetime]::Parse($recentEntry.Timestamp)
                        if (($now - $lastTime) -lt ($logInterval - [TimeSpan]::FromMinutes(5))) { continue }
                    } catch {}
                }

                [int64]$fc = 0
                if (-not ([int64]::TryParse(
                    (Get-SafeWmiProperty -Object $acpiBatteries[$i] -PropertyName "FullChargedCapacity"),
                    [ref]$fc))) { continue }

                $dcRaw = Get-DesignCapacity -Index $i
                [int64]$dc = 0
                if (-not ([int64]::TryParse(($dcRaw -replace '\D',''), [ref]$dc)) -or $dc -le 0) { continue }

                # Store raw health percentage — do NOT cap here so the trend log
                # preserves early-life overcapacity (102–105%) as a calibration signal.
                # The display layer caps at 100% for health classification display.
                $healthPctRaw = [math]::Round(($fc / $dc) * 100, 2)
                $healthPct    = $healthPctRaw

                # Cycle count — prefer Lenovo_Battery, fall back to Lenovo_Odometer,
                # then Win32_Battery for systems without SIF (e.g. AMD/newer models).
                $cycles = ""
                if ($i -lt $lbBatteries.Count) {
                    $rawCyc = Get-SafeWmiProperty -Object $lbBatteries[$i] -PropertyName "CycleCount"
                    [int64]$cyc = 0
                    if ([int64]::TryParse(($rawCyc -replace '\D',''), [ref]$cyc)) { $cycles = $cyc }
                } elseif ($odoObj) {
                    [int64]$cyc = 0
                    if ([int64]::TryParse(([string]$odoObj.Battery_cycles -replace '\D',''), [ref]$cyc)) { $cycles = $cyc }
                }
                # Win32_Battery fallback — available on some ACPI-only systems
                if ($cycles -eq "") {
                    try {
                        $w32b = @(Get-CimInstance -CimSession $script:CimSession -ClassName Win32_Battery -ErrorAction SilentlyContinue)
                        if ($w32b -and $i -lt $w32b.Count) {
                            [int64]$cyc = 0
                            $cyRaw = Get-SafeWmiProperty -Object $w32b[$i] -PropertyName "CycleCount" -DefaultValue $null
                            if ($cyRaw -and [int64]::TryParse(($cyRaw -replace '\D',''), [ref]$cyc) -and $cyc -gt 0) {
                                $cycles = $cyc
                            }
                        }
                    } catch {}
                }

                # Battery ID from alert cache or fallback label
                $batteryID = "Battery $i"
                if ($script:BatteryAlert -and $script:BatteryAlert.Batteries -and $i -lt $script:BatteryAlert.Batteries.Count) {
                    $cachedID = $script:BatteryAlert.Batteries[$i].BatteryID
                    if ($cachedID -and $cachedID -ne "Unavailable") { $batteryID = $cachedID }
                }

                # ── Data validation before writing ────────────────────────
                # Single $recentEntry lookup reused for all validation checks —
                # avoids querying $existing multiple times per battery per run.
                if ($fc -lt 100 -or $fc -gt 250000) { continue }
                if ($dc -lt 100 -or $dc -gt 250000) { continue }
                if ($healthPct -lt 1 -or $healthPct -gt 150) { continue }

                $lastEntry = $recentEntry  # already fetched at top of loop
                if ($lastEntry) {
                    # Health swing check — >20% vs last entry = bad WMI read, skip
                    [double]$lastHp = 0
                    if ([double]::TryParse($lastEntry.HealthPct, [ref]$lastHp) -and $lastHp -gt 0) {
                        if ([math]::Abs($healthPct - $lastHp) -gt 20) { continue }
                    }

                    # Design capacity consistency — DC should not change >5% between runs
                    [int64]$lastDc = 0
                    if ([int64]::TryParse($lastEntry.DesignCapacity, [ref]$lastDc) -and $lastDc -gt 0) {
                        $dcDrift = [math]::Abs($dc - $lastDc) / $lastDc
                        if ($dcDrift -gt 0.05) { continue }
                    }

                    # Cycle count regression — cycles must never decrease
                    if ($cycles -ne "" -and $lastEntry.CycleCount -ne "") {
                        [int64]$lastCyc = 0; [int64]$thisCyc = 0
                        if ([int64]::TryParse($lastEntry.CycleCount, [ref]$lastCyc) -and
                            [int64]::TryParse([string]$cycles, [ref]$thisCyc) -and
                            $thisCyc -lt $lastCyc) { continue }
                    }
                }

                $newRows += [PSCustomObject]@{
                    Timestamp      = $now.ToString("yyyy-MM-dd HH:mm:ss")
                    BatteryIndex   = $i
                    BatteryID      = $batteryID
                    FullCharge     = $fc
                    DesignCapacity = $dc
                    HealthPct      = $healthPct
                    CycleCount     = $cycles
                }
            } catch { Log-BatteryError "root\wmi" "BatteryFullChargedCapacity" $_ $i $null $null }
        }

        if ($newRows.Count -gt 0) {
            # Validate column structure before appending — if the existing CSV was
            # written by an older version of the script with different columns, a
            # silent append would produce a malformed file. Rebuild from scratch if
            # the headers don't match exactly.
            $expectedHeaders = @("Timestamp","BatteryIndex","BatteryID","FullCharge","DesignCapacity","HealthPct","CycleCount")
            if (Test-Path $logPath) {
                try {
                    $headerLine = (Get-Content $logPath -TotalCount 1 -ErrorAction Stop) -replace '"',''
                    $existingHeaders = $headerLine -split ','
                    $headersMatch = ($existingHeaders.Count -eq $expectedHeaders.Count)
                    if ($headersMatch) {
                        for ($h = 0; $h -lt $expectedHeaders.Count; $h++) {
                            if ($existingHeaders[$h].Trim() -ne $expectedHeaders[$h]) { $headersMatch = $false; break }
                        }
                    }
                    if (-not $headersMatch) {
                        # Headers mismatch — old format. Archive and start fresh.
                        $archivePath = $logPath -replace '\.csv$', "_archive_$(Get-Date -Format 'yyyyMMdd_HHmmss').csv"
                        Move-Item $logPath $archivePath -Force -ErrorAction SilentlyContinue
                        Log-Error "filesystem" "battery_trend.csv header mismatch — archived to $archivePath" $null
                    }
                } catch {}
            }
            $newRows | Export-Csv -Path $logPath -Append -NoTypeInformation -Force
        }
    } catch { Log-Error "filesystem" "battery_trend.csv" $_ }
}


function Show-BatteryHealthTrend {
    <#
    .SYNOPSIS
    Displays the battery health trend from the persistent log, including
    degradation rate and projection to the 80% replacement threshold.
    #>

    Clear-Host
    Write-Host "==============================================="
    Write-Host "  BATTERY HEALTH TREND"
    Write-Host "==============================================="
    Write-Host ""

    $logPath = Join-Path $env:LOCALAPPDATA "LenovoUtility\battery_trend.csv"

    if (-not (Test-Path $logPath)) {
        Write-Host "No trend data found yet." -ForegroundColor Yellow
        Write-Host "The log is written silently each time you run this script." -ForegroundColor DarkGray
        Write-Host "Run the script a few times over days or weeks to build a history." -ForegroundColor DarkGray
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    $rows = @()
    try { $rows = @(Import-Csv $logPath) } catch {
        Write-Host "Failed to read trend log: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    if ($rows.Count -eq 0) {
        Write-Host "Trend log is empty." -ForegroundColor Yellow
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    # Group by BatteryIndex
    $indices = $rows | Select-Object -ExpandProperty BatteryIndex -Unique | Sort-Object

    # Show 'Trend log available' banner if at least one battery has 2+ entries
    $hasTrendData = $false
    foreach ($idx in $indices) {
        if (($rows | Where-Object { $_.BatteryIndex -eq $idx }).Count -ge 2) {
            $hasTrendData = $true
            break
        }
    }
    if ($hasTrendData) {
        Write-Host "-----------------------------------------------" -ForegroundColor Green
        Write-Host "  Trend log available — degradation analysis" -ForegroundColor Green
        Write-Host "  ready below." -ForegroundColor Green
        Write-Host "-----------------------------------------------" -ForegroundColor Green
        Write-Host ""
    }

    foreach ($idx in $indices) {
        $battRows = @($rows | Where-Object { $_.BatteryIndex -eq $idx } | Sort-Object { [datetime]::Parse($_.Timestamp) })

        $battID = $battRows[-1].BatteryID
        Write-Host "Battery: $battID  (Index $idx)" -ForegroundColor Cyan
        Write-Host ("-" * 50)

        # Table header
        Write-Host ("  {0,-20} {1,8} {2,8} {3,10}" -f "Date", "Health%", "FullChg", "Cycles")
        Write-Host ("  {0,-20} {1,8} {2,8} {3,10}" -f "--------------------", "-------", "-------", "------")

        foreach ($row in $battRows) {
            [double]$hp = 0
            [double]::TryParse($row.HealthPct, [ref]$hp) | Out-Null
            $color = if ($hp -gt 100) { "Cyan" } elseif ($hp -ge 80) { "Green" } elseif ($hp -ge 70) { "Yellow" } elseif ($hp -ge 60) { "Magenta" } else { "Red" }
            $cycleDisplay = if ($row.CycleCount) { $row.CycleCount } else { "N/A" }
            $hpDisplay = if ($hp -gt 100) { "{0,7}%*" -f $row.HealthPct } else { "{0,7}% " -f $row.HealthPct }
            Write-Host ("  {0,-20} " -f $row.Timestamp) -NoNewline
            Write-Host $hpDisplay -ForegroundColor $color -NoNewline
            Write-Host ("{0,8} {1,10}" -f $row.FullCharge, $cycleDisplay)
        }
        # * = calibration headroom (>100% is normal early-life overcapacity, not an error)

        Write-Host ""

        # Trend analysis — need at least 2 entries with parseable timestamps
        $parsed = @()
        foreach ($row in $battRows) {
            [double]$hp = 0
            $ts = $null
            try { $ts = [datetime]::Parse($row.Timestamp) } catch { continue }
            if (-not [double]::TryParse($row.HealthPct, [ref]$hp)) { continue }
            $parsed += [PSCustomObject]@{ Timestamp = $ts; HealthPct = $hp }
        }

        if ($parsed.Count -lt 2) {
            Write-Host "  Not enough data points for trend analysis yet." -ForegroundColor DarkGray
            Write-Host "  (Need at least 2 entries recorded on different days)" -ForegroundColor DarkGray
            Write-Host ""
            continue
        }

        $first = $parsed[0]
        $last  = $parsed[-1]
        $spanDays = ($last.Timestamp - $first.Timestamp).TotalDays

        $firstDate = $first.Timestamp.Date
        $lastDate  = $last.Timestamp.Date

        if ($firstDate -eq $lastDate) {
            Write-Host "  All entries recorded on the same day — run again later for trend data." -ForegroundColor DarkGray
            Write-Host ""
            continue
        }

        if ($spanDays -lt 3) {
            Write-Host "  Early trend (low confidence — need more data)." -ForegroundColor DarkGray
            Write-Host "  Span so far: $([math]::Round($spanDays, 1)) days  ($($parsed.Count) entries)" -ForegroundColor DarkGray
            Write-Host "  Current Health   : " -NoNewline
            $hpColor = if ($last.HealthPct -ge 80) { "Green" } elseif ($last.HealthPct -ge 70) { "Yellow" } elseif ($last.HealthPct -ge 60) { "Magenta" } else { "Red" }
            Write-Host ("{0:N2}%" -f $last.HealthPct) -ForegroundColor $hpColor
            Write-Host ""
            continue
        }

        $confidence = if ($spanDays -ge 14) { "High confidence" } `
                      elseif ($spanDays -ge 7) { "Medium confidence" } `
                      else { "Low confidence — more data needed" }

        # ── Recalibration detection ───────────────────────────────────────
        # An upward jump of >=5% between consecutive entries indicates a
        # battery replacement or BMS recalibration. The trend calculation
        # must use only the most recent segment after the last jump —
        # mixing pre- and post-replacement data produces a meaningless rate.
        $recalibrationFound = $false
        $recalibrationDate  = $null
        $segmentStart       = 0

        for ($ri = 1; $ri -lt $parsed.Count; $ri++) {
            $jump = $parsed[$ri].HealthPct - $parsed[$ri - 1].HealthPct
            if ($jump -ge 5) {
                $recalibrationFound = $true
                $recalibrationDate  = $parsed[$ri].Timestamp
                $segmentStart       = $ri
            }
        }

        if ($recalibrationFound) {
            Write-Host "  ⚠ Recalibration detected : $($recalibrationDate.ToString('yyyy-MM-dd'))" -ForegroundColor Yellow
            Write-Host "    Health jumped upward — analysis uses data from this point only." -ForegroundColor DarkGray
            Write-Host ""
            # Trim parsed to post-recalibration segment only
            $parsed = @($parsed[$segmentStart..($parsed.Count - 1)])
            if ($parsed.Count -lt 2) {
                Write-Host "  Not enough post-recalibration data yet — run again on a different day." -ForegroundColor DarkGray
                Write-Host ""
                continue
            }
            $first     = $parsed[0]
            $last      = $parsed[-1]
            $spanDays  = ($last.Timestamp - $first.Timestamp).TotalDays
            $firstDate = $first.Timestamp.Date
            $lastDate  = $last.Timestamp.Date
            if ($firstDate -eq $lastDate) {
                Write-Host "  Post-recalibration records all from same day — come back tomorrow." -ForegroundColor DarkGray
                Write-Host ""
                continue
            }
        }

        # ── Least-squares linear regression ──────────────────────────────
        # More accurate than first-to-last slope — uses all data points,
        # which makes it outlier-resistant and stable with sparse data.
        # x = days since first entry, y = HealthPct
        $n       = $parsed.Count
        $x0      = $parsed[0].Timestamp
        $sumX    = 0.0; $sumY = 0.0; $sumXY = 0.0; $sumX2 = 0.0
        foreach ($pt in $parsed) {
            $x = ($pt.Timestamp - $x0).TotalDays
            $y = $pt.HealthPct
            $sumX  += $x;  $sumY  += $y
            $sumXY += $x * $y;  $sumX2 += $x * $x
        }
        $denom = ($n * $sumX2 - $sumX * $sumX)
        if ([math]::Abs($denom) -lt 1e-10) {
            $dropPerDay = 0; $slope = 0
        } else {
            $slope      = ($n * $sumXY - $sumX * $sumY) / $denom
            $dropPerDay = -$slope
        }
        $dropPerMonth = [math]::Round($dropPerDay * 30.44, 2)
        $currentHP    = $last.HealthPct

        # ── R² (coefficient of determination) ────────────────────────────
        $meanY     = $sumY / $n
        $intercept = ($meanY - $slope * ($sumX / $n))
        $ssTot = 0.0; $ssRes = 0.0
        foreach ($pt in $parsed) {
            $x    = ($pt.Timestamp - $x0).TotalDays
            $yHat = $slope * $x + $intercept
            $ssTot += ($pt.HealthPct - $meanY) * ($pt.HealthPct - $meanY)
            $ssRes += ($pt.HealthPct - $yHat)  * ($pt.HealthPct - $yHat)
        }
        $r2 = if ($ssTot -lt 1e-10) { 1.0 } else { [math]::Round(1 - ($ssRes / $ssTot), 2) }

        if ($n -ge 5) {
            $confidence = if ($r2 -ge 0.85) { "High  (R²=$r2)" } `
                          elseif ($r2 -ge 0.5) { "Medium  (R²=$r2)" } `
                          else { "Low — scattered data  (R²=$r2)" }
        }

        # ── Acceleration detection ────────────────────────────────────────
        $accelerating = $false
        if ($n -ge 6) {
            $mid   = [int]($n / 2)
            $half1 = @($parsed[0..($mid-1)])
            $half2 = @($parsed[$mid..($n-1)])

            foreach ($half in @($half1, $half2)) {
                $hn = $half.Count; $hSumX = 0.0; $hSumY = 0.0; $hSumXY = 0.0; $hSumX2 = 0.0
                foreach ($pt in $half) {
                    $x = ($pt.Timestamp - $x0).TotalDays
                    $hSumX += $x; $hSumY += $pt.HealthPct
                    $hSumXY += $x * $pt.HealthPct; $hSumX2 += $x * $x
                }
                $hd = ($hn * $hSumX2 - $hSumX * $hSumX)
                if ($half -eq $half1) {
                    $slope1 = if ([math]::Abs($hd) -lt 1e-10) { 0 } else { ($hn * $hSumXY - $hSumX * $hSumY) / $hd }
                } else {
                    $slope2 = if ([math]::Abs($hd) -lt 1e-10) { 0 } else { ($hn * $hSumXY - $hSumX * $hSumY) / $hd }
                }
            }
            if ($slope1 -lt 0 -and $slope2 -lt 0 -and $slope2 -lt ($slope1 * 1.5)) {
                $accelerating = $true
            }
        }

        # Rate colour coding
        $rateColor = if ($dropPerMonth -le 1.5) { "Green" } elseif ($dropPerMonth -le 3.0) { "Yellow" } else { "Red" }
        $rateLabel = if ($dropPerMonth -le 1.5) { "Normal" } elseif ($dropPerMonth -le 3.0) { "Elevated" } else { "Accelerated" }

        Write-Host "  Degradation Rate : " -NoNewline
        Write-Host ("{0:N2}%/month  ({1})" -f $dropPerMonth, $rateLabel) -ForegroundColor $rateColor

        if ($accelerating) {
            Write-Host "  ⚠ Degradation is accelerating — rate is worsening over time." -ForegroundColor Yellow
        }

        Write-Host "  Confidence       : $confidence" -ForegroundColor DarkGray
        Write-Host "  Span             : $([math]::Round($spanDays)) days  ($($parsed.Count) entries)"
        Write-Host "  Current Health   : " -NoNewline
        $hpColor = if ($currentHP -ge 80) { "Green" } elseif ($currentHP -ge 70) { "Yellow" } elseif ($currentHP -ge 60) { "Magenta" } else { "Red" }
        Write-Host ("{0:N2}%" -f $currentHP) -ForegroundColor $hpColor

        # Projection to 80% threshold
        if ($dropPerMonth -gt 0 -and $currentHP -gt 80) {
            $monthsTo80 = [math]::Round(($currentHP - 80) / $dropPerMonth, 1)
            $dateTo80   = (Get-Date).AddDays($monthsTo80 * 30.44)
            Write-Host "  Est. 80% reached : in ~$monthsTo80 months  (approx. $($dateTo80.ToString('MMM yyyy')))" -ForegroundColor $rateColor
        } elseif ($currentHP -le 80) {
            Write-Host "  Battery is already at or below the 80% replacement threshold." -ForegroundColor Yellow
        } else {
            Write-Host "  Rate too low to project meaningfully." -ForegroundColor DarkGray
        }

        Write-Host ""
    }

    $currentInterval = Get-TrendLogInterval
    Write-Host "Log file        : $logPath" -ForegroundColor DarkGray
    Write-Host "Log interval    : $($currentInterval.ToString('hh\:mm\:ss'))  (HH:MM:SS)" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  [C] Change interval    [ENTER] Back" -ForegroundColor DarkGray
    Write-Host ""
    $choice = (Read-Host "  Choice").Trim().ToUpper()

    if ($choice -eq "C") {
        Write-Host ""
        Write-Host "  Enter new interval in HH:MM:SS format." -ForegroundColor White
        Write-Host "  Examples:  24:00:00  /  12:00:00  /  06:00:00" -ForegroundColor DarkGray
        Write-Host ""
        while ($true) {
            $rawInput = (Read-Host "  New interval [HH:MM:SS]").Trim()
            $ts = [TimeSpan]::Zero
            if ([TimeSpan]::TryParse($rawInput, [ref]$ts) -and $ts.TotalMinutes -ge 1) {
                Set-TrendLogInterval -Interval $ts
                Write-Host ""
                Write-Host "  v Interval updated to $($ts.ToString('hh\:mm\:ss'))" -ForegroundColor Green
                Write-Host ""
                break
            }
            Write-Host "  Invalid — please enter HH:MM:SS (minimum 00:01:00)." -ForegroundColor Red
        }
        Read-Host "  Press ENTER"
    }
}


function Get-BatteryCapacityHistory {
    <#
    .SYNOPSIS
    Parses the capacity history table from powercfg /batteryreport /XML.

    .DESCRIPTION
    The battery report XML contains a CapacityHistory section that records
    full charge capacity and design capacity at regular intervals (typically
    weekly). This gives a real observed degradation curve rather than a
    single snapshot, enabling slope-based age estimation.

    Returns an array of PSCustomObjects sorted oldest-first:
      Timestamp       - DateTime of the measurement
      FullCharge      - Full charge capacity in mWh
      DesignCapacity  - Design capacity in mWh
      HealthPct       - FullCharge / DesignCapacity * 100 (rounded to 2dp)

    Returns an empty array if the report cannot be generated or parsed.
    The XML file is written to %TEMP% and deleted immediately after parsing.
    #>

    $entries = @()

    try {
        $xmlPath = Join-Path $env:TEMP "battery_history_$PID.xml"
        $null = & powercfg /batteryreport /XML /OUTPUT $xmlPath 2>$null

        if (-not (Test-Path $xmlPath)) { return $entries }

        [xml]$report = Get-Content $xmlPath -ErrorAction Stop
        Remove-Item $xmlPath -Force -ErrorAction SilentlyContinue

        $historyNodes = $report.BatteryReport.History.HistoryEntry
        if (-not $historyNodes) { return $entries }

        foreach ($node in $historyNodes) {
            try {
                [int64]$fc = 0
                [int64]$dc = 0
                if (-not ([int64]::TryParse($node.FullChargeCapacity, [ref]$fc))) { continue }
                if (-not ([int64]::TryParse($node.DesignCapacity,     [ref]$dc))) { continue }
                if ($dc -le 0 -or $fc -le 0) { continue }

                # powercfg uses ISO 8601 UTC timestamps in StartDate.
                # Use LocalStartDate when available for a human-readable local time.
                $ts = $null
                $tsStr = if ($node.LocalStartDate) { $node.LocalStartDate } else { $node.StartDate }
                try { $ts = [datetime]::Parse($tsStr) } catch { continue }

                # CycleCount is present per entry — capture it for the newest entry
                [int64]$cc = 0
                [int64]::TryParse($node.CycleCount, [ref]$cc) | Out-Null

                $entries += [PSCustomObject]@{
                    Timestamp      = $ts
                    FullCharge     = $fc
                    DesignCapacity = $dc
                    HealthPct      = [math]::Round(($fc / $dc) * 100, 2)
                    CycleCount     = $cc
                }
            }
            catch { Log-Error "powercfg" "batteryreport" $_ }
        }

        # Sort oldest first
        $entries = $entries | Sort-Object { [datetime]$_.Timestamp }
    }
    catch { Log-Error "powercfg" "batteryreport XML parse" $_ }

    return $entries
}


function Get-BatteryAgeEstimate {
    <#
    .SYNOPSIS
    Estimates battery age in years using three independent methods and cross-validates them.

    Method 1 - Cycle-based:
      Average laptop user does ~200-300 cycles/year (partial cycles, plugged in sometimes).
      Conservative baseline: 250 cycles/year.
      Source: ASUS, Lenovo, and independent battery longevity studies.

    Method 2 - Capacity-based:
      Li-ion batteries lose ~20% capacity after ~300 cycles (approx 1 year typical use).
      Capacity loss is non-linear: faster early, stabilizes mid-life, accelerates near EOL.
      We use a simplified linear model: 100% health = 0 years, 0% health = ~5 years.
      This is conservative and matches real-world laptop battery observations.

    Method 3 - History-based (slope):
      Uses the capacity history from powercfg /batteryreport /XML to compute the
      observed degradation rate (% per day) across all recorded entries. Extrapolates
      how long ago health was at 100% using that real measured slope. This is the
      most accurate method when sufficient history is available (>= 4 weeks of data).

    If methods agree within 1 year, confidence is High.
    If they diverge by 1-2 years, confidence is Medium with a likely explanation.
    If they diverge by more than 2 years, confidence is Low with usage pattern notes.
    #>
    param(
        [object]$CycleCount,
        [object]$HealthPercent,
        [object[]]$CapacityHistory = @()
    )

    $result = [PSCustomObject]@{
        CycleBasedYears    = $null
        CapacityBasedYears = $null
        HistoryBasedYears  = $null
        EstimatedYears     = $null
        Confidence         = "Unknown"
        Note               = ""
        HasCycleData       = $false
        HasCapacityData    = $false
        HasHistoryData     = $false
        HistoryEntryCount  = 0
        HistorySpanDays    = 0
    }

    # --- Method 1: Cycle-based estimate ---
    [int64]$cycles = 0
    if ($CycleCount -and [int64]::TryParse(($CycleCount -replace '\D',''), [ref]$cycles) -and $cycles -gt 0) {
        # 250 cycles/year is the conservative average for a typical laptop user
        $result.CycleBasedYears = [math]::Round($cycles / 250, 1)
        $result.HasCycleData = $true
    }

    # --- Method 2: Capacity-based estimate ---
    [double]$health = 0
    if ($HealthPercent -and [double]::TryParse([string]$HealthPercent, [ref]$health) -and $health -gt 0) {
        $capacityLoss = 100 - $health
        $result.CapacityBasedYears = [math]::Round($capacityLoss / 4.0, 1)
        if ($result.CapacityBasedYears -lt 0) { $result.CapacityBasedYears = 0 }
        $result.HasCapacityData = $true
    }

    # --- Method 3: History-based slope estimate ---
    # Requires at least 2 entries spanning at least 7 days to produce a
    # meaningful slope. With fewer entries the slope is too noisy to trust.
    if ($CapacityHistory -and $CapacityHistory.Count -ge 2) {
        $result.HistoryEntryCount = $CapacityHistory.Count

        $oldest = $CapacityHistory[0]
        $newest = $CapacityHistory[-1]
        $spanDays = ($newest.Timestamp - $oldest.Timestamp).TotalDays
        $result.HistorySpanDays = [math]::Round($spanDays, 0)

        if ($spanDays -ge 7) {
            $healthDrop = $oldest.HealthPct - $newest.HealthPct

            if ($healthDrop -gt 0) {
                $ratePerDay = $healthDrop / $spanDays
                $totalDaysToReach100 = (100 - $newest.HealthPct) / $ratePerDay
                $result.HistoryBasedYears = [math]::Round($totalDaysToReach100 / 365, 1)
                if ($result.HistoryBasedYears -lt 0) { $result.HistoryBasedYears = 0 }
                $result.HasHistoryData = $true
            }
            elseif ($healthDrop -le 0) {
                # No measurable degradation in the history window
                $result.HistoryBasedYears = 0
                $result.HasHistoryData = $true
            }
        }
    }

    # --- Cross-validate and determine confidence ---
    $availableEstimates = @()
    if ($result.HasCycleData)    { $availableEstimates += $result.CycleBasedYears }
    if ($result.HasCapacityData) { $availableEstimates += $result.CapacityBasedYears }
    if ($result.HasHistoryData)  { $availableEstimates += $result.HistoryBasedYears }

    if ($availableEstimates.Count -eq 0) {
        $result.Confidence = "Unknown"
        $result.Note = "Insufficient data. Neither cycle count, health percentage, nor capacity history is available."
        return $result
    }

    if ($availableEstimates.Count -eq 1) {
        $result.EstimatedYears = $availableEstimates[0]
        $result.Confidence = "Medium"
        if ($result.HasHistoryData) {
            $result.Note = "History-based estimate only ($($result.HistoryEntryCount) entries, $($result.HistorySpanDays) days). No other data available for cross-validation."
        }
        elseif ($result.HasCycleData) {
            $result.Note = "Cycle-based estimate only. No capacity data available for cross-validation."
        }
        else {
            $result.Note = "Capacity-based estimate only. No cycle data available for cross-validation."
        }
        return $result
    }

    $avg  = ($availableEstimates | Measure-Object -Average).Average
    $max  = ($availableEstimates | Measure-Object -Maximum).Maximum
    $min  = ($availableEstimates | Measure-Object -Minimum).Minimum
    $diff = $max - $min

    # Weight history more heavily when span is long (>= 90 days)
    if ($result.HasHistoryData -and $result.HistorySpanDays -ge 90) {
        $otherCount    = $availableEstimates.Count - 1
        $historyWeight = 0.50
        $otherWeight   = if ($otherCount -gt 0) { 0.50 / $otherCount } else { 0 }
        $weighted = $result.HistoryBasedYears * $historyWeight
        if ($result.HasCycleData)    { $weighted += $result.CycleBasedYears    * $otherWeight }
        if ($result.HasCapacityData) { $weighted += $result.CapacityBasedYears * $otherWeight }
        $result.EstimatedYears = [math]::Round($weighted, 1)
    }
    else {
        $result.EstimatedYears = [math]::Round($avg, 1)
    }

    if ($diff -le 1.0) {
        $result.Confidence = "High"
        $methodCount = $availableEstimates.Count
        $result.Note = "All $methodCount methods agree. Estimate is reliable."
    }
    elseif ($diff -le 2.0) {
        $result.Confidence = "Medium"
        if ($result.HasHistoryData -and $result.HasCycleData -and
            $result.HistoryBasedYears -lt $result.CycleBasedYears) {
            $result.Note = "History shows slower degradation than cycles suggest. Battery may have been partially cycled or used in cool conditions."
        }
        elseif ($result.HasCapacityData -and $result.HasCycleData -and
                $result.CycleBasedYears -lt $result.CapacityBasedYears) {
            $result.Note = "Capacity has degraded more than cycles suggest. Battery may have experienced high temperatures or prolonged storage at full charge."
        }
        else {
            $result.Note = "Methods show minor divergence. Estimate is approximate."
        }
    }
    else {
        $result.Confidence = "Low"
        if ($result.HasHistoryData -and $result.HistorySpanDays -lt 30) {
            $result.Note = "Significant divergence. Capacity history span is short ($($result.HistorySpanDays) days) -- slope estimate may not be representative yet."
        }
        elseif ($result.HasCycleData -and $result.HasCapacityData -and
                $result.CycleBasedYears -lt $result.CapacityBasedYears) {
            $result.Note = "Significant divergence: capacity loss greatly exceeds cycle count. Likely calendar aging from long-term storage or heat exposure."
        }
        else {
            $result.Note = "Significant divergence between methods. Actual age may vary considerably."
        }
    }

    return $result
}


function BatteryAgeEstimation {
    Show-Header
    Write-Host "[ Battery Age Estimation ]"
    Write-Host ""

    $cycles = $null
    $health = $null

    # --- Get cycle count from Lenovo EC ---
    if ((Test-LenovoNamespace) -and (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Odometer")) {
        try {
            $odo = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction Stop
            $cycles = ([string]$odo.Battery_cycles -replace '\D','')
            Write-Host "Cycle Count (Lenovo EC)  : $cycles"
        }
        catch {
            Log-Error "root\Lenovo" "Lenovo_Odometer" $_
            Write-Host "Cycle Count              : Unavailable (Lenovo EC not accessible)" -ForegroundColor Yellow
        }
    }
    else {
        Write-Host "Cycle Count              : Unavailable (Lenovo namespace not found)" -ForegroundColor Yellow
    }

    # --- Get capacity and calculate health ---
    try {
        $batteries = @(Get-WmiObject -Namespace root\wmi -Class BatteryFullChargedCapacity -ErrorAction SilentlyContinue)
        if ($batteries -and $batteries.Count -gt 0) {
            $fcRaw = Get-SafeWmiProperty -Object $batteries[0] -PropertyName "FullChargedCapacity"
            $dcRaw = Get-DesignCapacity -Index 0

            [int64]$fc = 0
            [int64]$dc = 0
            if ($null -ne $fcRaw -and $null -ne $dcRaw -and
                [int64]::TryParse($fcRaw.ToString(), [ref]$fc) -and
                [int64]::TryParse($dcRaw.ToString(), [ref]$dc) -and
                $dc -gt 0) {
                $health = [math]::Round(($fc / $dc) * 100, 2)
                Write-Host "Full Charge Capacity     : $fc mWh"
                Write-Host "Design Capacity          : $dc mWh"
                Write-Host "Health Percentage        : $health%"
            }
            else {
                Write-Host "Health Percentage        : Unavailable" -ForegroundColor Yellow
            }
        }
        else {
            Write-Host "Health Percentage        : Unavailable (no ACPI battery data)" -ForegroundColor Yellow
        }
    }
    catch {
        Log-Error "root\wmi" "BatteryFullChargedCapacity" $_
        Write-Host "Health Percentage        : Unavailable" -ForegroundColor Yellow
    }

    # --- Collect capacity history from powercfg battery report ---
    Write-Host ""
    Write-Host "[ Capacity History ]"
    Write-Host "Reading battery report..." -ForegroundColor Cyan
    $history = Get-BatteryCapacityHistory

    if ($history -and $history.Count -ge 2) {
        $spanDays = [math]::Round(($history[-1].Timestamp - $history[0].Timestamp).TotalDays, 0)
        Write-Host "  Entries  : $($history.Count)  (spanning $spanDays days)" -ForegroundColor DarkGray
        Write-Host "  Oldest   : $($history[0].Timestamp.ToString('yyyy-MM-dd'))  Health: $($history[0].HealthPct)%" -ForegroundColor DarkGray
        Write-Host "  Newest   : $($history[-1].Timestamp.ToString('yyyy-MM-dd'))  Health: $($history[-1].HealthPct)%" -ForegroundColor DarkGray
        $totalDrop = [math]::Round($history[0].HealthPct - $history[-1].HealthPct, 2)
        if ($totalDrop -gt 0) {
            Write-Host "  Degraded : $totalDrop% over $spanDays days" -ForegroundColor DarkGray
        }
        elseif ($totalDrop -le 0) {
            Write-Host "  Degraded : No measurable degradation in recorded history" -ForegroundColor DarkGray
        }

        # Use cycle count from newest history entry as fallback when EC is unavailable
        if ($null -eq $cycles -and $history[-1].CycleCount -gt 0) {
            $cycles = $history[-1].CycleCount
            Write-Host "  Cycle Count (from report): $cycles" -ForegroundColor DarkGray
        }
    }
    elseif ($history -and $history.Count -eq 1) {
        Write-Host "  Only 1 entry found — insufficient for slope calculation." -ForegroundColor Yellow
    }
    else {
        Write-Host "  No capacity history available (powercfg report returned no entries)." -ForegroundColor Yellow
    }

    Write-Host ""

    # --- Run estimation ---
    $estimate = Get-BatteryAgeEstimate -CycleCount $cycles -HealthPercent $health -CapacityHistory $history

    if ($estimate.Confidence -eq "Unknown") {
        Write-Host "[ Age Estimation ]" -ForegroundColor Yellow
        Write-Host "Insufficient data to estimate battery age." -ForegroundColor Yellow
        Write-Host $estimate.Note -ForegroundColor Yellow
    }
    else {
        Write-Host "[ Age Estimation ]"
        Write-Host ("-" * 50)

        if ($estimate.HasCycleData) {
            Write-Host "Cycle-based estimate     : ~$($estimate.CycleBasedYears) year(s)"
        }
        if ($estimate.HasCapacityData) {
            Write-Host "Capacity-based estimate  : ~$($estimate.CapacityBasedYears) year(s)"
        }
        if ($estimate.HasHistoryData) {
            Write-Host "History-based estimate   : ~$($estimate.HistoryBasedYears) year(s)  ($($estimate.HistoryEntryCount) entries, $($estimate.HistorySpanDays) days)"
        }

        Write-Host ""

        $confidenceColor = switch ($estimate.Confidence) {
            "High"   { "Green" }
            "Medium" { "Yellow" }
            "Low"    { "Magenta" }
            default  { "White" }
        }

        Write-Host "Estimated Age            : " -NoNewline
        Write-Host "~$($estimate.EstimatedYears) year(s)" -ForegroundColor $confidenceColor
        Write-Host "Confidence               : " -NoNewline
        Write-Host $estimate.Confidence -ForegroundColor $confidenceColor
        Write-Host ""
        Write-Host "Note: $($estimate.Note)" -ForegroundColor $confidenceColor
        Write-Host ""
        Write-Host "Disclaimer: This is a statistical estimate based on typical Li-ion" -ForegroundColor DarkGray
        Write-Host "degradation patterns. Actual age may vary with usage habits, temperature," -ForegroundColor DarkGray
        Write-Host "and whether the battery has been replaced." -ForegroundColor DarkGray
    }

    Write-Host ""
    Read-Host "Press ENTER"
}

