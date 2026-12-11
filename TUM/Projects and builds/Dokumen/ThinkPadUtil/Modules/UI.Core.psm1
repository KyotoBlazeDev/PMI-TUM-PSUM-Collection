# =============================================================================
# ThinkPad Utility Management — UI.Core
# Session init, CIM session, WMI helpers, header, disclaimer, error log, about screen
# =============================================================================

function New-ScriptCimSession {
    <#
    .SYNOPSIS
    Creates the shared CIM session stored in $script:CimSession and returns it.

    .DESCRIPTION
    A CIM session is a persistent, reusable connection to the local (or remote)
    CIM infrastructure. By creating one session at startup and passing it via
    -CimSession to every Get-CimInstance call, the script avoids the per-call
    overhead of implicitly opening and closing a DCOM/WinRM transport each time.

    Benefits:
      - Faster repeated queries within the same script session
      - Cleaner enterprise execution (single authenticated connection)
      - Forward-compatible with remote ThinkPad management (change
        New-CimSession -ComputerName to target a remote machine)

    Graceful degradation: if New-CimSession fails for any reason (policy
    restriction, WMI service issue), $script:CimSession is left as $null and
    every Get-CimInstance call falls back to its implicit local session.
    No function in this script checks for a null session before calling
    Get-CimInstance — passing $null to -CimSession is equivalent to omitting it.
    #>
    try {
        $script:CimSession = New-CimSession -ErrorAction Stop
    }
    catch {
        # Non-fatal: log the failure and continue without a shared session.
        # All Get-CimInstance calls will fall back to implicit local sessions.
        $script:ErrorLog += [PSCustomObject]@{
            TimeStamp        = Get-Date
            Namespace        = 'local'
            Class            = 'CimSession'
            Message          = "New-CimSession failed: $($_.Exception.Message). Falling back to implicit per-call sessions."
            StackTrace       = $_.Exception.StackTrace
            ScriptName       = $_.InvocationInfo.ScriptName
            ScriptLineNumber = $_.InvocationInfo.ScriptLineNumber
            Context          = 'Session initialisation'
            BatteryDetails   = $null
            FullException    = $_
        }
    }
}


function Log-Error {
    param($Namespace,$Class,$Exception)

    $ExceptionMessage = $Exception.Exception.Message
    $StackTrace = $Exception.Exception.StackTrace
    $InvocationInfo = $Exception.InvocationInfo

    $script:ErrorLog += [PSCustomObject]@{
        TimeStamp       = Get-Date
        Namespace       = $Namespace
        Class           = $Class
        Message         = $ExceptionMessage
        StackTrace      = $StackTrace
        ScriptName      = $InvocationInfo.ScriptName
        ScriptLineNumber = $InvocationInfo.ScriptLineNumber
        Context         = $null
        BatteryDetails  = $null
        FullException   = $Exception
    }
}


function Log-BatteryError {
    param($Namespace, $Class, $Exception, $BatteryIndex, $BatteryID, $BatteryDetails)

    $ExceptionMessage = $Exception.Exception.Message
    $StackTrace = $Exception.Exception.StackTrace
    $InvocationInfo = $Exception.InvocationInfo

    $contextString = "Battery Index: $BatteryIndex | Battery ID: $BatteryID"
    if ($BatteryDetails) {
        $contextString += " | InstanceName: $($BatteryDetails.InstanceName)"
    }

    $script:ErrorLog += [PSCustomObject]@{
        TimeStamp        = Get-Date
        Namespace        = $Namespace
        Class            = $Class
        Message          = $ExceptionMessage
        StackTrace       = $StackTrace
        ScriptName       = $InvocationInfo.ScriptName
        ScriptLineNumber = $InvocationInfo.ScriptLineNumber
        Context          = $contextString
        BatteryDetails   = $BatteryDetails
        FullException    = $Exception
    }
}


function Get-SystemInfo {
    <#
    .SYNOPSIS
    Queries Win32_ComputerSystem and Win32_BIOS once and caches the result
    in $script:SystemInfo. Subsequent calls return the cached object.
    #>
    if ($script:SystemInfo) { return $script:SystemInfo }

    $model       = "Unknown"
    $biosVersion = "Unknown"
    $biosDate    = "Unknown"

    try {
        $cs = Get-CimInstance -CimSession $script:CimSession -ClassName Win32_ComputerSystem -ErrorAction SilentlyContinue
        if ($cs) {
            # Win32_ComputerSystem.Model is the most reliable field for ThinkPad model strings
            $model = "$($cs.Manufacturer) $($cs.Model)".Trim()
        }
    } catch {}

    try {
        $bios = Get-CimInstance -CimSession $script:CimSession -ClassName Win32_BIOS -ErrorAction SilentlyContinue
        if ($bios) {
            $biosVersion = $bios.SMBIOSBIOSVersion
            # ReleaseDate is a CIM datetime — format to readable date
            if ($bios.ReleaseDate) {
                $biosDate = $bios.ReleaseDate.ToString("yyyy-MM-dd")
            }
        }
    } catch {}

    # Environment detection: domain-joined vs standalone workgroup
    $environment = "Standalone / Workgroup"
    $domainName  = ""
    try {
        $cs2 = Get-CimInstance -CimSession $script:CimSession -ClassName Win32_ComputerSystem -ErrorAction SilentlyContinue
        if ($cs2 -and $cs2.PartOfDomain) {
            $environment = "Domain-Joined (Enterprise)"
            $domainName  = if ($cs2.Domain) { $cs2.Domain } else { "" }
        }
    } catch {}

    $script:SystemInfo = [PSCustomObject]@{
        Model       = $model
        BIOSVersion = $biosVersion
        BIOSDate    = $biosDate
        Environment = $environment
        DomainName  = $domainName
    }

    return $script:SystemInfo
}


function Get-LenovoDeviceFamily {
    <#
    .SYNOPSIS
    Returns "ThinkPad" if this is a ThinkPad, otherwise "Other" or "Unknown".

    .DESCRIPTION
    The root\Lenovo WMI namespace is a ThinkPad-exclusive firmware feature.
    It is not present on any other Lenovo product line (IdeaPad, Yoga, Legion,
    IdeaCentre, ThinkBook, ThinkCentre, ThinkStation, etc.) by design —
    this is a firmware architecture decision, not a driver or configuration issue.

    Rather than enumerating every possible non-ThinkPad family name, the logic
    is intentionally binary:
      - "ThinkPad" : model string contains "ThinkPad" — namespace should be present
      - "Other"    : any other Lenovo device — namespace is absent by design
      - "Unknown"  : model string could not be read

    Uses $script:SystemInfo (already cached by Get-SystemInfo) — no extra WMI query.
    #>
    $si = Get-SystemInfo
    $model = $si.Model

    if (-not $model -or $model -eq "Unknown") { return "Unknown" }

    if ($model.ToUpper() -match "THINKPAD") { return "ThinkPad" }

    return "Other"
}


function Get-LenovoNamespaceUnavailableMessage {
    <#
    .SYNOPSIS
    Writes a device-aware explanation of why root\Lenovo is unavailable.

    .DESCRIPTION
    If this is a ThinkPad, the namespace should exist — absence means a driver
    problem, so repair advice is shown.

    If this is any other Lenovo device, root\Lenovo is absent by firmware design.
    No driver install or WMI repair will fix this. The user is told clearly that
    the feature is ThinkPad-exclusive and pointed to Lenovo Vantage instead.
    #>
    param(
        [string]$Feature = "this feature"
    )

    $family       = Get-LenovoDeviceFamily
    $sifInstalled = Test-SifInstalled
    $si           = Get-SystemInfo

    switch ($family) {
        "ThinkPad" {
            # ThinkPad — namespace should be present, absence is a driver problem
            Write-Host "root\Lenovo namespace not available." -ForegroundColor Red
            Write-Host ""
            if ($sifInstalled) {
                Write-Host "Lenovo System Interface Foundation (SIF) appears to be installed," -ForegroundColor Yellow
                Write-Host "but the root\Lenovo WMI namespace was not found." -ForegroundColor Yellow
                Write-Host ""
                Write-Host "Try:" -ForegroundColor Yellow
                Write-Host "  1. Restart the WMI service:  Restart-Service winmgmt"
                Write-Host "  2. Re-register the provider: mofcomp.exe"
                Write-Host "  3. Reinstall SIF from support.lenovo.com -> Drivers & Software"
            } else {
                Write-Host "Lenovo System Interface Foundation (SIF) is not installed." -ForegroundColor Yellow
                Write-Host ""
                Write-Host "SIF registers the root\Lenovo WMI namespace used for $Feature." -ForegroundColor Yellow
                Write-Host ""
                Write-Host "Install SIF from Lenovo Support:" -ForegroundColor Cyan
                Write-Host "  support.lenovo.com  ->  Drivers & Software"
                Write-Host "  Search: 'System Interface Foundation'"
            }
        }

        "Other" {
            # Any non-ThinkPad Lenovo device — absent by firmware design
            Write-Host "root\Lenovo namespace is not available on this device." -ForegroundColor Yellow
            Write-Host ""
            Write-Host "Device: $($si.Model)" -ForegroundColor DarkGray
            Write-Host ""
            Write-Host "The Lenovo EC WMI interface used for $Feature is a" -ForegroundColor Yellow
            Write-Host "ThinkPad-exclusive firmware feature. It is not present on" -ForegroundColor Yellow
            Write-Host "other Lenovo devices by design — this is not a driver or" -ForegroundColor Yellow
            Write-Host "configuration issue and cannot be resolved by installing SIF." -ForegroundColor Yellow
            Write-Host ""
            Write-Host "For battery and system information on this device," -ForegroundColor Cyan
            Write-Host "use the Lenovo Vantage app (available in the Microsoft Store)." -ForegroundColor Cyan
        }

        default {
            # Model string unreadable — generic fallback
            Write-Host "root\Lenovo namespace is not available on this system." -ForegroundColor Yellow
            Write-Host ""
            Write-Host "This interface is only supported on Lenovo ThinkPad systems." -ForegroundColor Yellow
        }
    }
}


function Show-Header {
    Clear-Host
    $si = Get-SystemInfo
    Write-Host "==============================================="
    Write-Host " THINKPAD UTILITY MANAGEMENT DASHBOARD V.1.2.0"
    Write-Host "==============================================="
    $modeLabel = if ($script:OutputMode -eq "User") { "User Mode" } else { "Engineer Mode" }
    $modeColor = if ($script:OutputMode -eq "User") { "Cyan" } else { "DarkGray" }
    Write-Host "  Mode: $modeLabel  (restart to change)" -ForegroundColor $modeColor
    Write-Host ""

    # ── [ SYSTEM INFO ] ──────────────────────────────────────────────────
    Write-Host "[ SYSTEM INFO ]" -ForegroundColor Cyan
    Write-Host "  Device      : $env:COMPUTERNAME"
    Write-Host "  Model       : $($si.Model)"
    Write-Host "  BIOS        : $($si.BIOSVersion)  ($($si.BIOSDate))"
    # Environment: show domain name when joined, plain label otherwise
    $envDisplay = if ($si.DomainName) { "$($si.Environment)  ($($si.DomainName))" } else { $si.Environment }
    $envColor   = if ($si.Environment -match "Domain") { "Cyan" } else { "DarkGray" }
    Write-Host "  Environment : " -NoNewline
    Write-Host $envDisplay -ForegroundColor $envColor
    Write-Host ""

    # ── [ BATTERY STATUS ] ───────────────────────────────────────────────
    Write-Host "[ BATTERY STATUS ]" -ForegroundColor Cyan
    if ($script:BatteryAlert -and $script:BatteryAlert.Available) {
        $worst  = $script:BatteryAlert.WorstSeverity
        $emoji  = @{0="  OK"; 1="⚠"; 2="⚠"; 3="❗"; 4="🔥"}[$worst]
        $phrase = @{0="Healthy"; 1="Below 80%"; 2="Poor"; 3="Critical"; 4="FAILURE"}[$worst]
        $color  = @{0="Green"; 1="Cyan"; 2="Yellow"; 3="Magenta"; 4="Red"}[$worst]
        Write-Host "  Health      : " -NoNewline
        Write-Host "$emoji $phrase" -ForegroundColor $color -NoNewline
        if ($worst -ge 1) {
            Write-Host "  → see option 5" -ForegroundColor DarkGray
        } else {
            Write-Host ""
        }
    } else {
        Write-Host "  Health      : " -NoNewline
        Write-Host "Not detected / limited info" -ForegroundColor DarkGray
    }

    if ($script:ErrorLog.Count -gt 0) {
        Write-Host "  Issues      : " -NoNewline
        Write-Host "$($script:ErrorLog.Count) error(s) logged this session  [Option 13 to view]" -ForegroundColor Red
    }
    Write-Host ""
    # Displayed whenever any battery has Severity >= 1 (health below 80%).
    # Shows each affected battery individually on its own line with its
    # classification and percentage, so PowerBridge dual-battery models
    # report both cells clearly.
    if ($script:BatteryAlert -and $script:BatteryAlert.Available -and $script:BatteryAlert.WorstSeverity -ge 1) {
        $bannerColor = switch ($script:BatteryAlert.WorstSeverity) {
            1 { "Cyan" }; 2 { "Yellow" }; 3 { "Magenta" }; 4 { "Red" }
            default { "Yellow" }
        }
        $bannerIcon = switch ($script:BatteryAlert.WorstSeverity) {
            1 { "⚠" }; 2 { "⚠" }; 3 { "❗" }; 4 { "🔥" }
            default { "⚠" }
        }
        $bannerLabel = switch ($script:BatteryAlert.WorstSeverity) {
            1 { "BATTERY ATTENTION RECOMMENDED" }
            2 { "BATTERY HEALTH FAIR — MONITOR CLOSELY" }
            3 { "BATTERY HEALTH POOR — REPLACEMENT ADVISED" }
            4 { "BATTERY CRITICAL — REPLACE IMMEDIATELY" }
            default { "BATTERY ALERT" }
        }
        Write-Host "-----------------------------------------------" -ForegroundColor $bannerColor
        Write-Host "  $bannerIcon  $bannerLabel  $bannerIcon" -ForegroundColor $bannerColor
        foreach ($b in $script:BatteryAlert.Batteries) {
            if ($b.Severity -ge 1) {
                $bLabel = if ($b.BatteryID -and $b.BatteryID -ne "Unavailable") { $b.BatteryID } else { "Battery $($b.Index)" }
                Write-Host "     $bLabel`: $($b.Classification) — $($b.HealthPercent)%  [Select Option 5 for full analysis]" -ForegroundColor $bannerColor
            }
        }
        Write-Host "-----------------------------------------------" -ForegroundColor $bannerColor
    }

    Write-Host ""
}


function Show-Disclaimer {
    Clear-Host
    Write-Host "===============================================" -ForegroundColor Yellow
    Write-Host "DISCLAIMER" -ForegroundColor Yellow
    Write-Host "===============================================" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "This diagnostic script uses publicly available Windows and ACPI interfaces to read system information. Some optional data sources referenced by the script—such as community forums, blogs, Discord servers, or third‑party utilities—are not Lenovo‑official resources."
    Write-Host ""
    Write-Host "Lenovo is not responsible for moderating, maintaining, or validating external tools like fan Discord servers, blogs, forums, social media, and other similar services."
    Write-Host ""
    Write-Host "This project utilizes publicly documented Lenovo WMI interfaces available on supported ThinkPad systems."
    Write-Host ""
    Write-Host "This script is provided for educational and diagnostic purposes only. Unauthorized modifications or firmware may adversely affect warranty coverage."
    Write-Host "This project is not affiliated with or endorsed by Lenovo."
    Write-Host ""
    Write-Host "ThinkPad is a trademark of Lenovo."
    Write-Host ""
    Write-Host "You must choose to Accept to continue. You may Exit without accepting if you do not agree."
    Write-Host ""
    do {
        $response = Read-Host "Type 'A' to Accept and continue, or 'E' to Exit without accepting"
        if ($null -ne $response) {
            switch ($response.Trim().ToUpper()) {
                "A" { return }          # proceed with script
                "E" { Clear-Host; Write-Host "Exiting..."; Exit } # exit immediately
                default { Write-Host "Invalid selection. Please enter 'A' or 'E'." -ForegroundColor Yellow }
            }
        }
        else {
            Write-Host "Invalid selection. Please enter 'A' or 'E'." -ForegroundColor Yellow
        }
    } while ($true)
}


function Get-LenovoConfigPath {
    Join-Path $env:LOCALAPPDATA "LenovoUtility\config.json"
}


function Show-About {
    Show-Header
    Write-Host "[ About ]"
    Write-Host ""

    # Version & build
    Write-Host "ThinkPad Utility Management" -ForegroundColor Cyan
    Write-Host "Version 1.1.3" -ForegroundColor White
    Write-Host ""

    # Built with
    Write-Host "Built with Windows PowerShell, ChatGPT GPT 5.4, and Claude Sonnet 4.6" -ForegroundColor DarkGray
    Write-Host ""

    # Description
    Write-Host "A read-only diagnostic tool for ThinkPad systems." -ForegroundColor Gray
    Write-Host "Reads battery health, cycle data, warranty, and memory" -ForegroundColor Gray
    Write-Host "information via Windows WMI and Lenovo EC interfaces." -ForegroundColor Gray
    Write-Host ""

    Write-Host ("=" * 47)
    Write-Host ""

    # Legal notices - plain text, no hyperlinks (console environment)
    Write-Host "Legal" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "This project is not affiliated with or endorsed" -ForegroundColor DarkGray
    Write-Host "by Lenovo. ThinkPad is a trademark of Lenovo." -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "This script is provided for educational and" -ForegroundColor DarkGray
    Write-Host "diagnostic purposes only. It makes no modifications" -ForegroundColor DarkGray
    Write-Host "to system configuration, firmware, or settings." -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "Third-party battery replacements are a consumer" -ForegroundColor DarkGray
    Write-Host "right under EU Battery Regulation (2027)." -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "Battery age estimation results are statistical" -ForegroundColor DarkGray
    Write-Host "approximations. Actual age may vary based on usage" -ForegroundColor DarkGray
    Write-Host "habits, temperature, and service history." -ForegroundColor DarkGray
    Write-Host ""

    Write-Host ("=" * 47)
    Write-Host ""

    # Third-party notices
    Write-Host "Third-Party Notices" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Battery degradation model based on published" -ForegroundColor DarkGray
    Write-Host "Li-ion cycle life research. Design capacity" -ForegroundColor DarkGray
    Write-Host "resolved via powercfg /batteryreport (Windows" -ForegroundColor DarkGray
    Write-Host "built-in utility) as a fallback data source." -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "Battery manufacturer identification is provided" -ForegroundColor DarkGray
    Write-Host "for informational purposes only. Third-party" -ForegroundColor DarkGray
    Write-Host "replacements are a consumer right under EU law." -ForegroundColor DarkGray
    Write-Host ""

    Write-Host ("=" * 47)
    Write-Host ""

    # Privacy notice
    Write-Host "Privacy" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "This script runs entirely on the local machine." -ForegroundColor DarkGray
    Write-Host "No data is transmitted, collected, or stored" -ForegroundColor DarkGray
    Write-Host "outside of the optional local export report." -ForegroundColor DarkGray
    Write-Host ""

    Read-Host "Press ENTER"
}


function Test-LenovoNamespace {
    try {
        $lenovoNS = Get-CimInstance -CimSession $script:CimSession -Namespace root -ClassName __Namespace -ErrorAction SilentlyContinue | Where-Object Name -eq "Lenovo"
        return $null -ne $lenovoNS
    }
    catch {
        # Fallback: try to query a Lenovo class directly
        try {
            $null = Get-CimClass -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction SilentlyContinue
            return $true
        }
        catch {
            return $false
        }
    }
}


function Test-SifInstalled {
    <#
    .SYNOPSIS
    Detects whether the Lenovo System Interface Foundation (SIF) driver package
    is installed on this system.

    .DESCRIPTION
    SIF (formerly "Lenovo System Interface Foundation" or "System Interface
    Foundation") is the Lenovo driver package that registers the root\Lenovo
    WMI namespace and the EC-facing WMI classes (Lenovo_Odometer,
    Lenovo_BiosSetting, Lenovo_WarrantyInformation, etc.).

    Options 2 (Lenovo Battery Cycles) and 5 (Comprehensive Battery Analysis)
    depend on SIF. Without it, the root\Lenovo namespace does not exist and
    every WMI call against it will fail with 0x8004100E (Invalid Namespace).

    Detection strategy (most-to-least reliable):
      1. Registry uninstall key scan (HKLM Uninstall hives, 64-bit and 32-bit).
         Reads DisplayName values directly from the Windows installer database
         without invoking Win32_Product, which triggers a full MSI consistency
         check and can cause unintended repair actions on every installed package.
      2. Lenovo-specific registry key written by the SIF installer.
      3. SIF service presence (ImControllerService / sifservice).
    Returns $true if SIF appears to be installed, $false otherwise.
    #>

    # Strategy 1: Registry uninstall key scan.
    # Checks both the 64-bit and 32-bit (WOW6432Node) uninstall hives so the
    # detection works regardless of whether SIF was installed as a 32-bit or
    # 64-bit package. Reading registry values is instantaneous and has no
    # side effects, unlike Win32_Product which triggers MSI reconfiguration.
    $uninstallPaths = @(
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
    )
    try {
        foreach ($regPath in $uninstallPaths) {
            if (-not (Test-Path $regPath)) { continue }
            $found = Get-ChildItem -Path $regPath -ErrorAction SilentlyContinue |
                ForEach-Object { Get-ItemProperty -Path $_.PSPath -ErrorAction SilentlyContinue } |
                Where-Object { $_.DisplayName -match "System Interface Foundation|Lenovo Service Bridge" } |
                Select-Object -First 1
            if ($found) { return $true }
        }
    } catch {}

    # Strategy 2: Lenovo-specific registry key written by the SIF installer.
    try {
        if (Test-Path "HKLM:\SOFTWARE\Lenovo\SystemInterfaceFoundation") { return $true }
        if (Test-Path "HKLM:\SOFTWARE\WOW6432Node\Lenovo\SystemInterfaceFoundation") { return $true }
    } catch {}

    # Strategy 3: SIF service presence.
    try {
        $svc = Get-Service -Name "ImControllerService","sifservice" -ErrorAction SilentlyContinue |
            Where-Object { $null -ne $_.Status } |
            Select-Object -First 1
        if ($svc) { return $true }
    } catch {}

    return $false
}


function Test-CommercialVantage {
    <#
    .SYNOPSIS
    Detects whether Lenovo Commercial Vantage (or its predecessor, Lenovo Vantage
    Enterprise) is installed and has deployed the CDRT Odometer WMI classes.

    .DESCRIPTION
    The CDRT (Commercial Deployment Readiness Tool) Odometer solution is deployed
    by Lenovo Commercial Vantage. It registers custom WMI classes in root\Lenovo
    that track the cumulative life story of the ThinkPad hardware: CPU uptime,
    accelerometer shock events, and thermal throttle events.

    These classes are distinct from the SIF-provided Lenovo_Odometer fields —
    they are written by the CDRT MOF files and may or may not be present even
    when SIF is installed. Commercial Vantage is common in corporate/enterprise
    environments and is typically deployed via MDM or SCCM.

    Detection strategy:
      1. Lenovo-specific registry key written by the Commercial Vantage installer.
      2. Registry uninstall key scan (HKLM Uninstall hives, 64-bit and 32-bit).
         Reads DisplayName values directly — no Win32_Product, no MSI side effects.
      3. Service presence check for the Commercial Vantage service.
      4. Direct WMI class probe on Lenovo_Odometer in root\Lenovo —
         if the class exists and exposes CPU_uptime, CDRT is deployed regardless
         of how Commercial Vantage was detected.
    Returns $true if Commercial Vantage / CDRT appears present, $false otherwise.
    #>

    # Strategy 1: Lenovo-specific registry key written by the CV installer.
    try {
        if (Test-Path "HKLM:\SOFTWARE\Lenovo\Commercial Vantage")             { return $true }
        if (Test-Path "HKLM:\SOFTWARE\WOW6432Node\Lenovo\Commercial Vantage") { return $true }
    } catch {}

    # Strategy 2: Registry uninstall key scan.
    # Avoids Win32_Product entirely — reading DisplayName from the uninstall
    # hive is instantaneous and triggers no MSI reconfiguration or repair.
    $uninstallPaths = @(
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
    )
    try {
        foreach ($regPath in $uninstallPaths) {
            if (-not (Test-Path $regPath)) { continue }
            $found = Get-ChildItem -Path $regPath -ErrorAction SilentlyContinue |
                ForEach-Object { Get-ItemProperty -Path $_.PSPath -ErrorAction SilentlyContinue } |
                Where-Object { $_.DisplayName -match "Commercial Vantage|Vantage Enterprise" } |
                Select-Object -First 1
            if ($found) { return $true }
        }
    } catch {}

    # Strategy 3: Service
    try {
        $svc = Get-Service -Name "LenovoVantageService","ImControllerService" -ErrorAction SilentlyContinue |
            Where-Object { $_.DisplayName -match "Vantage" } |
            Select-Object -First 1
        if ($svc) { return $true }
    } catch {}

    # Strategy 4: Direct WMI class probe — CDRT fields present on the class
    try {
        $cls = Get-CimClass -Namespace root\Lenovo -ClassName Lenovo_Odometer -ErrorAction SilentlyContinue
        if ($cls -and ($cls.CimClassProperties | Where-Object { $_.Name -match "CPU_uptime|cpu_uptime" })) {
            return $true
        }
    } catch {}

    return $false
}


function Test-WmiClass {
    param(
        [string]$Namespace = "root\cimv2",
        [string]$ClassName
    )
    
    try {
        $class = Get-CimClass -Namespace $Namespace -ClassName $ClassName -ErrorAction SilentlyContinue
        return $null -ne $class
    }
    catch {
        return $false
    }
}


function Get-SafeWmiProperty {
    param(
        [object]$Object,
        [string]$PropertyName,
        [object]$DefaultValue = "Unavailable"
    )
    
    try {
        if ($Object -and $null -ne $Object.$PropertyName) {
            return $Object.$PropertyName
        }
    }
    catch {
        # Silently fail and return default
    }
    
    return $DefaultValue
}


function Format-PassFail {
    <#
    .SYNOPSIS
    Writes a labelled metric line with a colour-coded PASS / WARN / FAIL badge.

    Parameters
      Label   — left-hand column label (padded to 22 chars)
      Value   — the raw value string to display
      Status  — "PASS", "WARN", or "FAIL"
      Indent  — optional leading spaces (default "  ")
    #>
    param(
        [string]$Label,
        [string]$Value,
        [ValidateSet("PASS","WARN","FAIL","INFO")]
        [string]$Status = "INFO",
        [string]$Indent = "  "
    )
    $badgeColor = switch ($Status) {
        "PASS" { "Green"  }
        "WARN" { "Yellow" }
        "FAIL" { "Red"    }
        "INFO" { "DarkGray" }
    }
    $badge = switch ($Status) {
        "PASS" { "✔ PASS" }
        "WARN" { "⚠ WARN" }
        "FAIL" { "✘ FAIL" }
        "INFO" { "  INFO" }
    }
    $labelPadded = $Label.PadRight(22)
    Write-Host "$Indent$labelPadded : $Value" -NoNewline
    Write-Host "  [$badge]" -ForegroundColor $badgeColor
}


function Show-ErrorLog {
    Show-Header
    Write-Host "[ Error Log Viewer ]"
    Write-Host ""

    if ($script:ErrorLog.Count -eq 0) {
        Write-Host "No errors logged this session." -ForegroundColor Green
        Write-Host ""
        Read-Host "Press ENTER"
        return
    }

    Write-Host "Total errors this session: $($script:ErrorLog.Count)" -ForegroundColor Red
    Write-Host ""

    $index = 0
    foreach ($err in $script:ErrorLog) {
        $index++
        Write-Host ("=" * 50) -ForegroundColor DarkGray
        Write-Host "Error #$index" -ForegroundColor Red
        Write-Host ("=" * 50) -ForegroundColor DarkGray

        Write-Host "Time      : $($err.TimeStamp)"
        Write-Host "Namespace : $($err.Namespace)"
        Write-Host "Class     : $($err.Class)"

        Write-Host "Message   : " -NoNewline
        Write-Host $err.Message -ForegroundColor Yellow

        if ($err.Context) {
            Write-Host "Context   : $($err.Context)"
        }

        if ($err.ScriptName -or $err.ScriptLineNumber) {
            Write-Host "Location  : $($err.ScriptName) line $($err.ScriptLineNumber)" -ForegroundColor DarkGray
        }

        if ($err.BatteryDetails) {
            Write-Host "Battery   :"
            Write-Host "  InstanceName        : $($err.BatteryDetails.InstanceName)" -ForegroundColor DarkGray
            Write-Host "  FullChargedCapacity : $($err.BatteryDetails.FullChargedCapacity)" -ForegroundColor DarkGray
            Write-Host "  DesignedCapacity    : $($err.BatteryDetails.DesignedCapacity)" -ForegroundColor DarkGray
        }

        if ($err.StackTrace) {
            Write-Host "Stack     :" -ForegroundColor DarkGray
            # Print each stack frame on its own line, indented
            $err.StackTrace -split "`n" | ForEach-Object {
                Write-Host "  $($_.Trim())" -ForegroundColor DarkGray
            }
        }

        Write-Host ""
    }

    Read-Host "Press ENTER"
}

