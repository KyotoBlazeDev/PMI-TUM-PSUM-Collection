# =============================================================================
# ThinkPad Utility Management  —  Entry Point
# Version 1.2.0
#
# Run this file directly. All feature modules are dot-sourced from ./Modules/.
#
# Folder layout:
#   ThinkPad_Utility_Management.ps1   ← this file (entry point)
#   Modules/
#     UI.Core.psm1
#     Battery.Core.psm1
#     Battery.Thermal.psm1
#     Battery.Trend.psm1
#     Battery.Threshold.psm1
#     System.Hardware.psm1
#     System.Health.psm1
#     System.CDRT.psm1
#     System.Warranty.psm1
#     Export.psm1
# =============================================================================

Clear-Host

# ── Administrator privilege check with auto-elevation ────────────────────
# The root\wmi and root\Lenovo WMI namespaces communicate directly with the
# system BIOS and Embedded Controller (EC). Windows restricts access to these
# namespaces to Administrator-level processes to prevent unprivileged software
# from reading or modifying firmware-level hardware state. Without elevation,
# every WMI call in this script will fail mid-session with opaque access-denied
# errors rather than surfacing a clear message to the user.
#
# When not running as Administrator, attempt to relaunch this script elevated
# via a UAC prompt. If UAC is declined or unavailable, display a clear
# explanation of why elevation is required before exiting.

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {

    try {
        $scriptPath = $MyInvocation.MyCommand.Path

        # A resolved path is required to relaunch — the script must be saved to disk.
        # Scripts piped into PowerShell or pasted into a console have no path and
        # cannot be relaunched automatically.
        if (-not $scriptPath) {
            throw "Script path is unavailable. Save the script to a .ps1 file and run it directly."
        }

        # Trigger a UAC elevation prompt and relaunch this script in a new
        # elevated PowerShell process. The current non-elevated instance exits
        # immediately so two copies never run side by side.
        Start-Process -FilePath "powershell.exe" `
                      -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`"" `
                      -Verb RunAs `
                      -ErrorAction Stop
        Exit

    }
    catch {
        # Reached when: UAC was declined, UAC is disabled by policy, or the
        # script path could not be resolved (pipe / unsaved buffer scenario).
        Clear-Host
        Write-Host ""
        Write-Host "  ACCESS DENIED" -ForegroundColor Red
        Write-Host ""

        if ($_.Exception.Message -match "canceled by the user|was canceled") {
            # User clicked "No" on the UAC prompt
            Write-Host "  UAC elevation was cancelled." -ForegroundColor Yellow
        }
        else {
            # Any other failure (policy block, missing path, etc.)
            Write-Host "  Could not elevate automatically:" -ForegroundColor Yellow
            Write-Host "  $($_.Exception.Message)" -ForegroundColor DarkGray
            Write-Host ""
            Write-Host "  Right-click PowerShell and select" -ForegroundColor Gray
            Write-Host "  'Run as Administrator', then try again." -ForegroundColor Gray
        }

        Write-Host ""
        Write-Host "  Why elevation is required:" -ForegroundColor Cyan
        Write-Host "  This script reads data directly from your ThinkPad's BIOS and" -ForegroundColor Gray
        Write-Host "  Embedded Controller (EC) via the root\wmi and root\Lenovo WMI" -ForegroundColor Gray
        Write-Host "  namespaces. Windows restricts access to these interfaces to" -ForegroundColor Gray
        Write-Host "  Administrator processes only, to prevent unprivileged software" -ForegroundColor Gray
        Write-Host "  from reading or modifying firmware-level hardware state." -ForegroundColor Gray
        Write-Host ""
        Read-Host "  Press ENTER to exit"
        Exit
    }
}

$script:ErrorLog    = @()
$script:SystemInfo  = $null
$script:CimSession  = $null   # Shared CIM session — initialised after Show-Disclaimer
$script:BatteryAlert = $null  # Cached battery alert state — populated by Get-BatteryAlertState
$script:MenuLoopCount = 0     # Counts menu iterations — used to trigger guided battery analysis
$script:GuidedAnalysisShown = $false  # Ensures auto-prompt fires only once per session
$script:OutputMode  = "Engineer"      # "User" or "Engineer" — set at startup, governs output verbosity

# ── Load feature modules ──────────────────────────────────────────────────────
. "$PSScriptRoot\Modules\UI.Core.psm1"
. "$PSScriptRoot\Modules\Battery.Core.psm1"
. "$PSScriptRoot\Modules\Battery.Thermal.psm1"
. "$PSScriptRoot\Modules\Battery.Trend.psm1"
. "$PSScriptRoot\Modules\Battery.Threshold.psm1"
. "$PSScriptRoot\Modules\System.Hardware.psm1"
. "$PSScriptRoot\Modules\System.Health.psm1"
. "$PSScriptRoot\Modules\System.CDRT.psm1"
. "$PSScriptRoot\Modules\System.Warranty.psm1"
. "$PSScriptRoot\Modules\Export.psm1"

Show-Disclaimer

# ── Output Mode Selection ─────────────────────────────────────────────────────
# Asked once per session, immediately after the disclaimer.
# User Mode    — plain-language summaries; ideal for end-users and quick checks
# Engineer Mode — full raw data dump; the original behaviour (default)
Clear-Host
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host "  OUTPUT MODE" -ForegroundColor Cyan
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  U  User Mode     — Plain language summaries" -ForegroundColor White
Write-Host "                     Best for: end-users, quick health checks" -ForegroundColor DarkGray
Write-Host ""
Write-Host "  E  Engineer Mode — Full raw data dump (default)" -ForegroundColor White
Write-Host "                     Best for: diagnostics, IT, procurement" -ForegroundColor DarkGray
Write-Host ""
do {
    $modeInput = (Read-Host "Select mode [U/E, default E]").Trim().ToUpper()
    if ($modeInput -eq "" -or $modeInput -eq "E") {
        $script:OutputMode = "Engineer"
        break
    }
    elseif ($modeInput -eq "U") {
        $script:OutputMode = "User"
        break
    }
    else {
        Write-Host "  Please enter U or E." -ForegroundColor Yellow
    }
} while ($true)

# Initialise the shared CIM session now that elevation is confirmed.
# Must be called after Show-Disclaimer so UAC self-elevation has already
# completed and the process token is elevated before connecting.
New-ScriptCimSession

# Query battery health once at startup and cache it in $script:BatteryAlert.
# This runs silently in the background — the result is surfaced in Show-Header
# and the main menu so reactive users see the alert the moment they open the script.
$null = Get-BatteryAlertState

# Silently append a health snapshot to the persistent trend log.
# Duplicate suppression inside the function prevents multiple entries per day.
Write-BatteryTrendLog

# ── One-time welcome notice ───────────────────────────────────────────────
# Shown only on the very first launch (flag file written to %TEMP% afterward).
# Gives first-time users immediate context on what this tool does and why
# battery health matters — without interrupting repeat users at all.
$welcomeFlag = "$env:TEMP\ThinkPadUtil_Notice.flag"
if (-not (Test-Path $welcomeFlag)) {
    Clear-Host
    Write-Host "===============================================" -ForegroundColor Cyan
    Write-Host "  Welcome to ThinkPad Utility Management" -ForegroundColor Cyan
    Write-Host "===============================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "This tool surfaces hardware and battery information that Windows"
    Write-Host "doesn't easily show — pulled directly from your ThinkPad's firmware"
    Write-Host "and Lenovo EC (Embedded Controller) WMI interface."
    Write-Host ""
    Write-Host "Most importantly: check battery health early." -ForegroundColor Yellow
    Write-Host "Degraded batteries cause short runtime, sudden shutdowns,"
    Write-Host "and in severe cases, swelling or safety risk."
    Write-Host ""
    Write-Host "→ If your ThinkPad feels like it dies too fast, start with options 1–5." -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Press ENTER to continue..."
    Read-Host | Out-Null
    "seen" | Out-File $welcomeFlag -Encoding ascii
}


do {
    Show-Header

    # ── Guided-mode auto-prompt (#5) ─────────────────────────────────────
    # After the user has browsed the menu 2 times without selecting a battery
    # option, and any battery is critically degraded (Severity >= 3), gently
    # surface the Comprehensive Battery Analysis once. Fires only once per
    # session so it never becomes intrusive to power users.
    $script:MenuLoopCount++
    if (-not $script:GuidedAnalysisShown -and
        $script:MenuLoopCount -ge 2 -and
        $script:BatteryAlert -and
        $script:BatteryAlert.Available -and
        $script:BatteryAlert.WorstSeverity -ge 3) {

        $script:GuidedAnalysisShown = $true
        $guideColor = switch ($script:BatteryAlert.WorstSeverity) {
            1 { "Cyan" }; 2 { "Yellow" }; 3 { "Magenta" }; 4 { "Red" }
            default { "Yellow" }
        }
        Write-Host "-----------------------------------------------" -ForegroundColor $guideColor
        Write-Host "  Battery concern detected. Would you like to run" -ForegroundColor $guideColor
        Write-Host "  Option 5 (Comprehensive Battery Analysis) now?" -ForegroundColor $guideColor
        Write-Host "  Press Y to run it, or any other key to skip." -ForegroundColor DarkGray
        Write-Host "-----------------------------------------------" -ForegroundColor $guideColor
        $guided = Read-Host "Run analysis now? [Y/any key to skip]"
        if ($guided.Trim().ToUpper() -eq "Y") {
            ComprehensiveBatteryAnalysis
            continue
        }
        Show-Header
    }

    # Build alert suffix for battery-related menu items
    # Shown next to battery options when any battery is degraded
    $alertSuffix = ""
    $alertColor  = "White"
    if ($script:BatteryAlert -and $script:BatteryAlert.Available -and $script:BatteryAlert.WorstSeverity -ge 1) {
        $alertSuffix = "  [!] $($script:BatteryAlert.SummaryLine)"
        $alertColor  = switch ($script:BatteryAlert.WorstSeverity) {
            1 { "Cyan" }; 2 { "Yellow" }; 3 { "Magenta" }; 4 { "Red" }
            default { "White" }
        }
    }

    # ── Battery status banner above the menu ────────────────────────────
    # Shows a colored summary line when any battery has Severity >= 1,
    # so the alert is visible before the user even reads the menu.
    if ($alertSuffix) {
        Write-Host "Battery Status Alert: $($script:BatteryAlert.SummaryLine)" -ForegroundColor $alertColor
        Write-Host ""
    }

    Write-Host "1. Battery Static Data"
    Write-Host "2. Lenovo Battery Cycles"
    Write-Host "3. Warranty Info"
    Write-Host -NoNewline "4. Full Charge Capacity"
    if ($alertSuffix) { Write-Host $alertSuffix -ForegroundColor $alertColor } else { Write-Host "" }
    Write-Host -NoNewline "5. Comprehensive Battery Analysis"
    if ($alertSuffix) { Write-Host $alertSuffix -ForegroundColor $alertColor } else { Write-Host "" }
    Write-Host "6. Memory Info"
    Write-Host "7. Export Report"
    Write-Host "8. Diagnostic Info"
    Write-Host -NoNewline "9. Battery Age Estimation"
    if ($alertSuffix) { Write-Host $alertSuffix -ForegroundColor $alertColor } else { Write-Host "" }
    Write-Host "10. Battery Charge Threshold"
    Write-Host "11. CDRT Odometer"
    Write-Host "12. About"
    Write-Host "13. Error Log Viewer"
    Write-Host "14. ThinkPad Health Score"
    Write-Host "15. BIOS Update Check"
    Write-Host -NoNewline "16. Battery Health Trend"
    if ($alertSuffix) { Write-Host $alertSuffix -ForegroundColor $alertColor } else { Write-Host "" }
    Write-Host "17. Deployment Readiness"
    Write-Host "18. Exit"
    Write-Host ""

    $choice = Read-Host "Select option"

    switch ($choice) {
        "1"  { BatteryStaticData }
        "2"  { LenovoEC }
        "3"  { WarrantyInfo }
        "4"  { FullCharge }
        "5"  { ComprehensiveBatteryAnalysis }
        "6"  { MemoryInfo }
        "7"  { ExportReport }
        "8"  { DiagnosticInfo }
        "9"  { BatteryAgeEstimation }
        "10" { ChargeThresholdManager }
        "11" { Show-CdrtOdometer }
        "12" { Show-About }
        "13" { Show-ErrorLog }
        "14" { Show-ThinkPadHealthScore }
        "15" { Show-BiosUpdateCheck }
        "16" { Show-BatteryHealthTrend }
        "17" { Show-DeploymentReadiness }
    }

} while ($choice -ne "18")

# Tear down the shared CIM session cleanly before exiting.
if ($script:CimSession) {
    Remove-CimSession -CimSession $script:CimSession -ErrorAction SilentlyContinue
    $script:CimSession = $null
}

Clear-Host
Write-Host "Exiting..."
