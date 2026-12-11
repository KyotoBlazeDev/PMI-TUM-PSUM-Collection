# =============================================================================
# ThinkPad Utility Management — Battery.Threshold
# Charge threshold read/write — Lenovo BIOS WMI interface
# =============================================================================

function Get-ChargeThreshold {
    <#
    .SYNOPSIS
    Reads battery charge threshold settings from Lenovo_BiosSetting (root\wmi).
    Returns a PSCustomObject with StartThreshold, StopThreshold, and raw setting names.
    Returns $null if the class is unavailable or no threshold settings are found.

    The CurrentSetting property format is: "SettingName,CurrentValue"
    Setting names vary by ThinkPad model and firmware generation.
    Known names: CustomChargeThreshold, BatteryChargeThresholdStart, BatteryChargeThresholdStop.
    We scan for any setting containing "threshold" or "charge" to maximize compatibility.
    #>

    $result = [PSCustomObject]@{
        StartThreshold     = $null
        StopThreshold      = $null
        StartSettingName   = $null
        StopSettingName    = $null
        RawStart           = $null
        RawStop            = $null
        Supported          = $false
        UnsupportedReason  = ""
    }

    if (-not (Test-LenovoNamespace)) {
        $result.UnsupportedReason = "Lenovo WMI namespace not available."
        return $result
    }

    try {
        $settings = @(Get-WmiObject -Namespace root\wmi -Class Lenovo_BiosSetting -ErrorAction Stop)

        if (-not $settings -or $settings.Count -eq 0) {
            $result.UnsupportedReason = "Lenovo_BiosSetting returned no settings."
            return $result
        }

        # Scan for start threshold — known setting names and patterns
        $startNames = @("BatteryChargeThresholdStart", "CustomThresholdStart", "ChargeStartThreshold")
        $startSetting = $null
        foreach ($name in $startNames) {
            $startSetting = $settings | Where-Object { $_.CurrentSetting -like "$name,*" } | Select-Object -First 1
            if ($startSetting) { break }
        }
        # Broad fallback scan
        if (-not $startSetting) {
            $startSetting = $settings | Where-Object {
                $_.CurrentSetting -match '(?i)(start|begin).*(threshold|charge)' -or
                $_.CurrentSetting -match '(?i)(threshold|charge).*(start|begin)'
            } | Select-Object -First 1
        }

        # Scan for stop threshold — known setting names and patterns
        $stopNames = @("BatteryChargeThresholdStop", "CustomThresholdStop", "ChargeStopThreshold")
        $stopSetting = $null
        foreach ($name in $stopNames) {
            $stopSetting = $settings | Where-Object { $_.CurrentSetting -like "$name,*" } | Select-Object -First 1
            if ($stopSetting) { break }
        }
        # Broad fallback scan
        if (-not $stopSetting) {
            $stopSetting = $settings | Where-Object {
                $_.CurrentSetting -match '(?i)(stop|end).*(threshold|charge)' -or
                $_.CurrentSetting -match '(?i)(threshold|charge).*(stop|end)'
            } | Select-Object -First 1
        }

        if (-not $startSetting -and -not $stopSetting) {
            $result.UnsupportedReason = "No charge threshold settings found in Lenovo_BiosSetting. This ThinkPad model may not support threshold control via WMI, or the setting names differ from known patterns."
            return $result
        }

        $result.Supported = $true

        if ($startSetting) {
            $parts = $startSetting.CurrentSetting -split ',', 2
            $result.StartSettingName = $parts[0].Trim()
            $result.RawStart         = $startSetting.CurrentSetting
            [int]$sv = 0
            if ($parts.Count -ge 2 -and [int]::TryParse($parts[1].Trim(), [ref]$sv)) {
                $result.StartThreshold = $sv
            }
        }

        if ($stopSetting) {
            $parts = $stopSetting.CurrentSetting -split ',', 2
            $result.StopSettingName = $parts[0].Trim()
            $result.RawStop         = $stopSetting.CurrentSetting
            [int]$sv = 0
            if ($parts.Count -ge 2 -and [int]::TryParse($parts[1].Trim(), [ref]$sv)) {
                $result.StopThreshold = $sv
            }
        }

        return $result
    }
    catch {
        Log-Error "root\wmi" "Lenovo_BiosSetting" $_
        $result.UnsupportedReason = "Failed to query Lenovo_BiosSetting: $($_.Exception.Message)"
        return $result
    }
}


function Set-ChargeThreshold {
    <#
    .SYNOPSIS
    Writes a charge threshold value to Lenovo_SetBiosSetting and commits it via
    Lenovo_SaveBiosSettings. Returns the return code string from the WMI method.

    The setting string format is: "SettingName,Value" (case-sensitive).
    Changes take effect on next reboot — the EC reads thresholds at boot time.

    Return codes from Lenovo WMI:
      "Success"          - Change staged successfully, reboot required
      "Not Supported"    - This setting is not supported on this model
      "Invalid Parameter"- Value or setting name is wrong
      "Access Denied"    - Supervisor password required
      "BIOS Error"       - Firmware-level failure
    #>
    param(
        [string]$SettingName,
        [int]$Value,
        [string]$SupervisorPassword = ""
    )

    try {
        $setter = Get-WmiObject -Namespace root\wmi -Class Lenovo_SetBiosSetting -ErrorAction Stop

        # Build the setting string — with or without supervisor password
        $settingString = if ($SupervisorPassword -ne "") {
            "$SettingName,$Value,$SupervisorPassword,ascii,us"
        } else {
            "$SettingName,$Value"
        }

        $setResult = $setter.SetBiosSetting($settingString)
        $returnCode = $setResult.Return

        if ($returnCode -eq "Success") {
            # Commit the staged change
            $saver = Get-WmiObject -Namespace root\wmi -Class Lenovo_SaveBiosSettings -ErrorAction Stop
            if ($SupervisorPassword -ne "") {
                $saver.SaveBiosSettings("$SupervisorPassword,ascii,us") | Out-Null
            } else {
                $saver.SaveBiosSettings() | Out-Null
            }
        }

        return $returnCode
    }
    catch {
        Log-Error "root\wmi" "Lenovo_SetBiosSetting" $_
        return "Exception: $($_.Exception.Message)"
    }
}


function ChargeThresholdManager {
    Show-Header
    Write-Host "[ Battery Charge Threshold Manager ]"
    Write-Host ""

    # ── Check Lenovo namespace ───────────────────────────────────────────
    if (-not (Test-LenovoNamespace)) {
        Get-LenovoNamespaceUnavailableMessage -Feature "charge threshold control"
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    # ── Read current thresholds ──────────────────────────────────────────
    Write-Host "Reading current charge thresholds..." -ForegroundColor Cyan
    $thresholds = Get-ChargeThreshold

    if (-not $thresholds.Supported) {
        Write-Host ""
        Write-Host "Charge threshold control is not available on this system." -ForegroundColor Yellow
        Write-Host ""
        Write-Host "Reason: $($thresholds.UnsupportedReason)" -ForegroundColor DarkGray
        Write-Host ""
        Write-Host "Note: Not all ThinkPad models expose threshold settings via WMI." -ForegroundColor DarkGray
        Write-Host "      If your model supports thresholds, use Lenovo Vantage instead." -ForegroundColor DarkGray
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    Write-Host ""
    Write-Host "[ Current Thresholds ]"
    Write-Host ("-" * 50)

    if ($null -ne $thresholds.StartThreshold) {
        Write-Host "Start Charging At : " -NoNewline
        Write-Host "$($thresholds.StartThreshold)%" -ForegroundColor Cyan
        Write-Host "  Setting name    : $($thresholds.StartSettingName)" -ForegroundColor DarkGray
    } else {
        Write-Host "Start Threshold   : Not available" -ForegroundColor Yellow
    }

    if ($null -ne $thresholds.StopThreshold) {
        Write-Host "Stop Charging At  : " -NoNewline
        Write-Host "$($thresholds.StopThreshold)%" -ForegroundColor Cyan
        Write-Host "  Setting name    : $($thresholds.StopSettingName)" -ForegroundColor DarkGray
    } else {
        Write-Host "Stop Threshold    : Not available" -ForegroundColor Yellow
    }

    Write-Host ""

    # ── Warning block ────────────────────────────────────────────────────
    Write-Host ("=" * 50) -ForegroundColor Yellow
    Write-Host "  WARNING — READ BEFORE CHANGING THRESHOLDS" -ForegroundColor Yellow
    Write-Host ("=" * 50) -ForegroundColor Yellow
    Write-Host ""
    Write-Host "  • Changes are written directly to BIOS/EC firmware." -ForegroundColor Yellow
    Write-Host "  • The new values take effect on the NEXT REBOOT." -ForegroundColor Yellow
    Write-Host "  • Start threshold MUST be lower than Stop threshold." -ForegroundColor Yellow
    Write-Host "  • Recommended range: Start 40-75%, Stop 60-80%." -ForegroundColor Yellow
    Write-Host "  • Setting Stop to 100% disables the upper limit." -ForegroundColor Yellow
    Write-Host "  • A BIOS Supervisor Password may be required." -ForegroundColor Yellow
    Write-Host "  • This tool is NOT affiliated with Lenovo." -ForegroundColor Yellow
    Write-Host ""
    Write-Host ("=" * 50) -ForegroundColor Yellow
    Write-Host ""

    $proceed = Read-Host "Change thresholds? Type 'Y' to continue or any other key to cancel"
    if ($proceed.Trim().ToUpper() -ne "Y") {
        Write-Host "Cancelled." -ForegroundColor DarkGray
        Read-Host "Press ENTER"
        return
    }

    # ── Collect new values ───────────────────────────────────────────────
    Write-Host ""

    # Start threshold
    $newStart = $null
    if ($thresholds.StartSettingName) {
        do {
            $rawInput = Read-Host "Enter new Start threshold (1-99, or press ENTER to keep $($thresholds.StartThreshold)%)"
            if ($rawInput.Trim() -eq "") {
                $newStart = $null  # keep current
                break
            }
            [int]$parsed = 0
            if ([int]::TryParse($rawInput.Trim(), [ref]$parsed) -and $parsed -ge 1 -and $parsed -le 99) {
                $newStart = $parsed
                break
            }
            Write-Host "Invalid value. Enter a number between 1 and 99." -ForegroundColor Red
        } while ($true)
    }

    # Stop threshold
    $newStop = $null
    if ($thresholds.StopSettingName) {
        do {
            $rawInput = Read-Host "Enter new Stop threshold (2-100, or press ENTER to keep $($thresholds.StopThreshold)%)"
            if ($rawInput.Trim() -eq "") {
                $newStop = $null  # keep current
                break
            }
            [int]$parsed = 0
            if ([int]::TryParse($rawInput.Trim(), [ref]$parsed) -and $parsed -ge 2 -and $parsed -le 100) {
                $newStop = $parsed
                break
            }
            Write-Host "Invalid value. Enter a number between 2 and 100." -ForegroundColor Red
        } while ($true)
    }

    # ── Validate start < stop ────────────────────────────────────────────
    $effectiveStart = if ($null -ne $newStart) { $newStart } else { $thresholds.StartThreshold }
    $effectiveStop  = if ($null -ne $newStop)  { $newStop  } else { $thresholds.StopThreshold  }

    if ($null -ne $effectiveStart -and $null -ne $effectiveStop -and $effectiveStart -ge $effectiveStop) {
        Write-Host ""
        Write-Host "Error: Start threshold ($effectiveStart%) must be lower than Stop threshold ($effectiveStop%)." -ForegroundColor Red
        Write-Host "No changes were made." -ForegroundColor Red
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    if ($null -eq $newStart -and $null -eq $newStop) {
        Write-Host ""
        Write-Host "No changes entered. Nothing was written." -ForegroundColor DarkGray
        Read-Host "Press ENTER"
        return
    }

    # ── Supervisor password ──────────────────────────────────────────────
    Write-Host ""
    Write-Host "If a BIOS Supervisor Password is set, enter it below." -ForegroundColor DarkGray
    Write-Host "Leave blank if no Supervisor Password is configured." -ForegroundColor DarkGray
    $svpInput = Read-Host "Supervisor Password (leave blank if none)"
    $svp = $svpInput.Trim()

    # ── Final confirmation ───────────────────────────────────────────────
    Write-Host ""
    Write-Host "Summary of changes to be written:" -ForegroundColor Cyan
    if ($null -ne $newStart) {
        Write-Host "  Start threshold : $($thresholds.StartThreshold)% -> $newStart%" -ForegroundColor White
    }
    if ($null -ne $newStop) {
        Write-Host "  Stop threshold  : $($thresholds.StopThreshold)% -> $newStop%" -ForegroundColor White
    }
    Write-Host ""
    Write-Host "Changes take effect on next reboot." -ForegroundColor Yellow
    Write-Host ""

    $confirm = Read-Host "Type 'CONFIRM' to write to firmware, or any other key to cancel"
    if ($confirm.Trim().ToUpper() -ne "CONFIRM") {
        Write-Host "Cancelled. No changes were written." -ForegroundColor DarkGray
        Read-Host "Press ENTER"
        return
    }

    # ── Apply changes ────────────────────────────────────────────────────
    Write-Host ""
    $allSuccess = $true

    if ($null -ne $newStart -and $thresholds.StartSettingName) {
        Write-Host "Writing Start threshold..." -NoNewline
        $rc = Set-ChargeThreshold -SettingName $thresholds.StartSettingName -Value $newStart -SupervisorPassword $svp
        if ($rc -eq "Success") {
            Write-Host " OK" -ForegroundColor Green
        } else {
            Write-Host " FAILED ($rc)" -ForegroundColor Red
            $allSuccess = $false
        }
    }

    if ($null -ne $newStop -and $thresholds.StopSettingName) {
        Write-Host "Writing Stop threshold..." -NoNewline
        $rc = Set-ChargeThreshold -SettingName $thresholds.StopSettingName -Value $newStop -SupervisorPassword $svp
        if ($rc -eq "Success") {
            Write-Host " OK" -ForegroundColor Green
        } else {
            Write-Host " FAILED ($rc)" -ForegroundColor Red
            $allSuccess = $false
        }
    }

    Write-Host ""

    if ($allSuccess) {
        Write-Host "Thresholds written successfully." -ForegroundColor Green
        Write-Host "Reboot your ThinkPad to apply the new charge thresholds." -ForegroundColor Yellow
    } else {
        Write-Host "One or more values failed to write." -ForegroundColor Red
        Write-Host ""
        Write-Host "Common causes:" -ForegroundColor Yellow
        Write-Host "  • Incorrect or missing Supervisor Password" -ForegroundColor Yellow
        Write-Host "  • Setting not supported on this firmware version" -ForegroundColor Yellow
        Write-Host "  • Script not running as Administrator" -ForegroundColor Yellow
    }

    Write-Host ""
    Read-Host "Press ENTER"
}

