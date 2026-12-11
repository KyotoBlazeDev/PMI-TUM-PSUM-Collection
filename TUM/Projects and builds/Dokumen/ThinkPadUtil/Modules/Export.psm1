# =============================================================================
# ThinkPad Utility Management — Export
# Full session report export
# =============================================================================

function ExportReport {

    # Resolve Documents via the Windows shell API (handles OneDrive redirection).
    # Falls back to $env:USERPROFILE\Documents if the API returns empty.
    $documentsPath = [Environment]::GetFolderPath([Environment+SpecialFolder]::MyDocuments)
    if (-not $documentsPath -or -not (Test-Path $documentsPath)) {
        $documentsPath = "$env:USERPROFILE\Documents"
    }

    # Dedicated subfolder — keeps reports out of both Desktop and Documents root.
    # Created automatically on first run; subsequent runs reuse it.
    $reportDir = Join-Path $documentsPath "ThinkPad Reports"
    if (-not (Test-Path $reportDir)) {
        New-Item -ItemType Directory -Path $reportDir -Force | Out-Null
    }

    $reportPath = Join-Path $reportDir "ThinkPad_Report.txt"
    $errorPath  = Join-Path $reportDir "ThinkPad_ErrorLog.txt"

    [System.Collections.Generic.List[string]]$Report = @()

    $si = Get-SystemInfo

    $Report += "==============================================="
    $Report += " THINKPAD UTILITY MANAGEMENT — DIAGNOSTIC REPORT"
    $Report += " Generated  : $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    $Report += " Device     : $env:COMPUTERNAME"
    $Report += " Model      : $($si.Model)"
    $Report += " BIOS       : $($si.BIOSVersion)  ($($si.BIOSDate))"
    $Report += " Environment: $($si.Environment)$(if ($si.DomainName) { "  ($($si.DomainName))" })"
    $Report += "==============================================="
    $Report += ""

    # ════════════════════════════════════════════════
    # [ SYSTEM INFO ]
    # ════════════════════════════════════════════════
    $Report += "[ SYSTEM INFO ]"
    $Report += "  Device      : $env:COMPUTERNAME"
    $Report += "  Model       : $($si.Model)"
    $Report += "  BIOS        : $($si.BIOSVersion)  ($($si.BIOSDate))"
    $Report += "  Environment : $($si.Environment)$(if ($si.DomainName) { "  ($($si.DomainName))" })"
    $Report += ""

    # ════════════════════════════════════════════════
    # [ BATTERY RAW DATA ]
    # ════════════════════════════════════════════════
    $Report += "[ BATTERY RAW DATA ]"
    try {
        if (Test-WmiClass -ClassName "Win32_Battery") {
            $batteries = @(Get-CimInstance -CimSession $script:CimSession -ClassName Win32_Battery -ErrorAction SilentlyContinue)
            if (-not $batteries -or $batteries.Count -eq 0) {
                $Report += "  No batteries found."
            } else {
                foreach ($bat in $batteries) {
                    $Report += "  Battery ID     : $(Get-SafeWmiProperty -Object $bat -PropertyName 'DeviceID')"
                    $Report += "  Manufacturer   : $(Get-SafeWmiProperty -Object $bat -PropertyName 'Manufacturer')"
                    $Report += "  Serial         : $(Get-SafeWmiProperty -Object $bat -PropertyName 'SerialNumber')"
                    $Report += "  Charge         : $(Get-SafeWmiProperty -Object $bat -PropertyName 'EstimatedChargeRemaining') %"
                    $Report += ""
                }
            }
        } else {
            $Report += "  Win32_Battery not available."
        }
    } catch {
        Log-Error "root\cimv2" "Win32_Battery" $_
        $Report += "  Win32_Battery query failed."
    }

    if (Test-LenovoNamespace) {
        try {
            $odo = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction Stop
            $cycles = ([string]$odo.Battery_cycles -replace '\D','')
            $Report += "  Cycle Count    : $cycles"
            $Report += "  Shock Events   : $($odo.Shock_events)"
            $Report += "  Thermal Events : $($odo.Thermal_events)"
        } catch {
            Log-Error "root\Lenovo" "Lenovo_Odometer" $_
            $Report += "  Lenovo EC data unavailable."
        }
    } else {
        $Report += "  Lenovo EC      : root\Lenovo namespace not available."
    }
    $Report += ""

    # ════════════════════════════════════════════════
    # [ BATTERY ANALYSIS ]
    # ════════════════════════════════════════════════
    $Report += "[ BATTERY ANALYSIS ]"
    try {
        $reportCycles = 0
        if (Test-LenovoNamespace) {
            try {
                $odo2 = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction SilentlyContinue
                $reportCycles = ([string]$odo2.Battery_cycles -replace '\D','')
            } catch {}
        }

        $batteries = @(Get-WmiObject -Namespace root\wmi -Class BatteryFullChargedCapacity -ErrorAction SilentlyContinue)
        if ($batteries -and $batteries.Count -gt 0) {
            $index = 0
            foreach ($bat in $batteries) {
                try {
                    $FullCharge     = Get-SafeWmiProperty -Object $bat -PropertyName "FullChargedCapacity"
                    $DesignCapValue = Get-DesignCapacity -Index $index
                    $Manufacturer   = Get-BatteryManufacturer -Index $index

                    $classification = Get-BatteryClassification `
                        -DesignCapacity $DesignCapValue -FullChargeCapacity $FullCharge `
                        -CycleCount $reportCycles -Manufacturer $(if ($Manufacturer) { $Manufacturer } else { "Unknown" })

                    $healthStatus = if ($classification.Severity -eq 0)     { "PASS" }
                                    elseif ($classification.Severity -le 1)  { "WARN" }
                                    else                                      { "FAIL" }

                    $cycleStatus  = if ($reportCycles -eq 0)         { "INFO" }
                                    elseif ($reportCycles -lt 300)   { "PASS" }
                                    elseif ($reportCycles -lt 500)   { "WARN" }
                                    else                             { "FAIL" }

                    $Report += "  Battery $($index + 1)"
                    $Report += "  Manufacturer   : $(if ($Manufacturer) { $Manufacturer } else { "Unknown" })  [INFO]"
                    $Report += "  Health         : $($classification.HealthPercent)%  [$healthStatus]"
                    $Report += "  Cycle Count    : $(if ($reportCycles -gt 0) { "$reportCycles" } else { "N/A" })  [$cycleStatus]"
                    $Report += "  Rating         : $($classification.Classification)"
                    $Report += "  Summary        : $($classification.Message)"
                    $Report += ""
                    $index++
                } catch {
                    $Report += "  Battery $($index + 1) — analysis failed."
                    $Report += ""
                    $index++
                }
            }
        } else {
            $Report += "  No ACPI battery capacity data available."
        }
    } catch {
        $Report += "  Battery analysis could not be completed."
    }
    $Report += ""

    # ════════════════════════════════════════════════
    # [ LENOVO EC STATUS ]
    # ════════════════════════════════════════════════
    $Report += "[ LENOVO EC STATUS ]"
    if (Test-LenovoNamespace) {
        try {
            $w = Get-CimInstance -CimSession $script:CimSession -Namespace root\Lenovo -ClassName Lenovo_WarrantyInformation -ErrorAction Stop
            $Report += "  Warranty Serial : $($w.SerialNumber)"
            $Report += "  Warranty Start  : $($w.StartDate)"
            $Report += "  Warranty End    : $($w.EndDate)"
            $Report += "  Last Sync       : $($w.LastUpdateTime)"
        } catch {
            $Report += "  Warranty data unavailable."
        }
        $cdrt = Get-CdrtOdometerData
        if ($cdrt.Available) {
            $Report += "  CPU Uptime      : $(if ($null -ne $cdrt.CpuUptimeMinutes) { "~$([math]::Round($cdrt.CpuUptimeMinutes / 60, 1)) hours" } else { "N/A" })"
            $Report += "  Shock Events    : $(if ($null -ne $cdrt.ShockEvents) { $cdrt.ShockEvents } else { "N/A" })"
            $Report += "  Thermal Events  : $(if ($null -ne $cdrt.ThermalEvents) { $cdrt.ThermalEvents } else { "N/A" })"
        } else {
            $Report += "  CDRT Odometer   : Vantage not installed — skipped."
        }
    } else {
        $Report += "  root\Lenovo namespace not available on this system."
    }
    $Report += ""

    # ════════════════════════════════════════════════
    # [ MEMORY INFO ]
    # ════════════════════════════════════════════════
    $Report += "[ MEMORY INFO ]"
    try {
        $mem = Get-MemoryState
        if ($mem.ModuleCount -gt 0) {
            $memStatus = if ($mem.SpeedMismatch) { "WARN" } else { "PASS" }
            $Report += "  Total RAM      : $($mem.TotalRAMGB) GB  [$memStatus]"
            $Report += "  Modules        : $($mem.ModuleCount)"
            $Report += "  Speed Mismatch : $(if ($mem.SpeedMismatch) { "Yes  [WARN]" } else { "No  [PASS]" })"
            $modIdx = 0
            foreach ($m in $mem.Modules) {
                $Report += "  Module $($modIdx + 1)       : $($m.CapacityGB) GB  $($m.SpeedMHz) MHz  ($($m.Manufacturer))"
                $modIdx++
            }
        } else {
            $Report += "  $($mem.Message)"
        }
    } catch {
        $Report += "  Memory data unavailable."
    }
    $Report += ""

    # ════════════════════════════════════════════════
    # [ DEPLOYMENT READINESS ]
    # ════════════════════════════════════════════════
    $Report += "[ DEPLOYMENT READINESS ]"
    $dr = Get-DeploymentReadiness
    foreach ($key in $dr.Checks.Keys) {
        $chk   = $dr.Checks[$key]
        $label = $key.PadRight(20)
        $Report += "  $label : $($chk.Value)  [$($chk.Status)]"
    }
    $Report += ""
    $Report += "  Status : $($dr.Status)"
    $Report += ""

    # ── Save ─────────────────────────────────────────────────────────────
    $Report | Out-File $reportPath -Encoding UTF8

    if ($script:ErrorLog.Count -gt 0) {
        $ErrorOutput = @()
        foreach ($err in $script:ErrorLog) {
            $ErrorOutput += ("=" * 70)
            $ErrorOutput += "TimeStamp       : $($err.TimeStamp)"
            $ErrorOutput += "Namespace       : $($err.Namespace)"
            $ErrorOutput += "Class           : $($err.Class)"
            $ErrorOutput += "Message         : $($err.Message)"
            $ErrorOutput += "ScriptName      : $($err.ScriptName)"
            $ErrorOutput += "ScriptLineNumber: $($err.ScriptLineNumber)"
            if ($err.Context)       { $ErrorOutput += "Context         : $($err.Context)" }
            if ($err.BatteryDetails) {
                $ErrorOutput += "Battery Details :"
                $ErrorOutput += "  - InstanceName       : $($err.BatteryDetails.InstanceName)"
                $ErrorOutput += "  - FullChargedCapacity: $($err.BatteryDetails.FullChargedCapacity)"
                $ErrorOutput += "  - DesignedCapacity   : $($err.BatteryDetails.DesignedCapacity)"
            }
            $ErrorOutput += "StackTrace      : $($err.StackTrace)"
            $ErrorOutput += ""
        }
        $ErrorOutput | Out-File $errorPath -Encoding UTF8
    }

    Show-Header
    Write-Host "Report saved to:" -ForegroundColor Green
    Write-Host "  $reportPath"

    if ($script:ErrorLog.Count -gt 0) {
        Write-Host ""
        Write-Host "Error log saved to:" -ForegroundColor Yellow
        Write-Host "  $errorPath"
    }

    Write-Host ""
    $open = Read-Host "Open folder now? [Y / ENTER to skip]"
    if ($open.Trim().ToUpper() -eq "Y") {
        Start-Process explorer.exe $reportDir
    }
}

