# =============================================================================
# ThinkPad Utility Management — Battery.Thermal
# Thermal state engine — structured temperature classification and mode-aware rendering
# =============================================================================

function Get-ThermalState {
    <#
    .SYNOPSIS
    Converts a numeric battery temperature (Celsius) into a structured thermal
    state object consumed by both User Mode and Engineer Mode renderers.

    .DESCRIPTION
    Returns a PSCustomObject with:
      TempC         - Parsed numeric temperature (double)
      Level         - Human label: Cool / Warm / Elevated / Critical
      Impact        - One-line wear/safety consequence
      Advice        - Actionable recommendation for User Mode
      Color         - PowerShell console colour for this tier
      EngineerLabel - Compact bracket tag used in Engineer Mode output

    Tier thresholds (mirror existing colour tiers):
      <= 40 C  Cool      Green
      41-50 C  Warm      Yellow
      51-60 C  Elevated  Red
      > 60 C   Critical  Red  (bold)
    #>
    param([double]$TempC)

    if     ($TempC -gt 60) {
        return [PSCustomObject]@{
            TempC         = $TempC
            Level         = "Critical"
            Impact        = "Exceeds safe operating limits — risk of cell damage"
            Advice        = "Stop charging immediately. Allow the device to cool before resuming use."
            Color         = "Red"
            EngineerLabel = "[!] CRITICAL - Exceeds safe limits"
        }
    }
    elseif ($TempC -ge 51) {
        return [PSCustomObject]@{
            TempC         = $TempC
            Level         = "Elevated"
            Impact        = "Thermal stress range — accelerated electrolyte degradation"
            Advice        = "Reduce workload and ensure adequate ventilation. Avoid charging."
            Color         = "Red"
            EngineerLabel = "[!] ELEVATED - Thermal stress range (51-60 C)"
        }
    }
    elseif ($TempC -ge 41) {
        return [PSCustomObject]@{
            TempC         = $TempC
            Level         = "Warm"
            Impact        = "Moderate wear acceleration during sustained use"
            Advice        = "Reduce load while charging. Elevate the device for airflow if possible."
            Color         = "Yellow"
            EngineerLabel = "[!] WARM - High temperature (41-50 C)"
        }
    }
    else {
        return [PSCustomObject]@{
            TempC         = $TempC
            Level         = "Cool"
            Impact        = "No significant thermal wear"
            Advice        = "Temperature is within optimal range."
            Color         = "White"
            EngineerLabel = "Normal"
        }
    }
}


function Format-ThermalBlock {
    <#
    .SYNOPSIS
    Writes temperature output to the console in the correct format for the
    current $script:OutputMode ("User" or "Engineer").

    .DESCRIPTION
    User Mode    — structured [THERMAL STATE] block with Level, Impact, Advice
    Engineer Mode — compact inline label (original single-line format, upgraded)

    Parameters:
      ThermalState  — PSCustomObject from Get-ThermalState
      Indent        — leading spaces (default "  ")
      InlinePrefix  — text printed before the value in Engineer Mode
                      (e.g. "  Temperature          : ")
    #>
    param(
        [object]$ThermalState,
        [string]$Indent = "  ",
        [string]$InlinePrefix = "  Temperature          : "
    )

    if ($script:OutputMode -eq "User") {
        Write-Host ""
        Write-Host "${Indent}[ THERMAL STATE ]" -ForegroundColor $ThermalState.Color
        Write-Host "${Indent}  Level      : $($ThermalState.Level)  ($($ThermalState.TempC) C)" -ForegroundColor $ThermalState.Color
        Write-Host "${Indent}  Impact     : $($ThermalState.Impact)" -ForegroundColor DarkGray
        Write-Host "${Indent}  Advice     : $($ThermalState.Advice)" -ForegroundColor Cyan
        Write-Host ""
    }
    else {
        # Engineer Mode — inline, matches existing alignment
        Write-Host $InlinePrefix -NoNewline
        Write-Host "$($ThermalState.TempC) C" -ForegroundColor $ThermalState.Color -NoNewline
        Write-Host "  $($ThermalState.EngineerLabel)" -ForegroundColor $ThermalState.Color
    }
}


function Format-BatteryHealthLine {
    <#
    .SYNOPSIS
    Writes a battery health summary line in the correct format for the
    current $script:OutputMode ("User" or "Engineer").

    .DESCRIPTION
    User Mode    — plain-language sentence: "Battery is healthy (82%)"
    Engineer Mode — existing raw data line, unchanged

    Parameters:
      HealthPercent     - Numeric health % (double)
      Classification    - Classification string from Get-BatteryClassification
      ClassificationMsg - Full message from Get-BatteryClassification
      Severity          - Integer severity 0-4
      BatteryLabel      - Label prefix for Engineer Mode (e.g. "Battery #: L1D")
      Indent            - Leading spaces
    #>
    param(
        [double]$HealthPercent,
        [string]$Classification,
        [string]$ClassificationMsg,
        [int]$Severity,
        [string]$BatteryLabel = "",
        [string]$Indent = "  "
    )

    $color = switch ($Severity) {
        0 { "Green" }; 1 { "Cyan" }; 2 { "Yellow" }; 3 { "Magenta" }; 4 { "Red" }
        default { "White" }
    }

    if ($script:OutputMode -eq "User") {
        $sentence = switch ($Severity) {
            0 { "Battery is healthy ($HealthPercent%)" }
            1 { "Battery health is slightly below optimal ($HealthPercent%) — worth monitoring" }
            2 { "Battery health is fair ($HealthPercent%) — runtime will be noticeably shorter than new" }
            3 { "Battery health is poor ($HealthPercent%) — consider replacing soon" }
            4 { "Battery health is critical ($HealthPercent%) — replace immediately" }
            default { "Battery health: $HealthPercent%" }
        }
        if ($BatteryLabel -and $BatteryLabel -ne "") {
            Write-Host "${Indent}$BatteryLabel`: " -NoNewline -ForegroundColor DarkGray
        }
        Write-Host "${Indent}$sentence" -ForegroundColor $color
    }
    else {
        Write-Host "${Indent}Classification       : " -NoNewline
        Write-Host $Classification -ForegroundColor $color
        Write-Host "${Indent}Status               : " -NoNewline
        Write-Host $ClassificationMsg -ForegroundColor $color
    }
}

