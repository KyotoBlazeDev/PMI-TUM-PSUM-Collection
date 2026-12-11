# =============================================================================
# ThinkPad Utility Management — System.Hardware
# Memory info, diagnostics, BIOS update check
# =============================================================================

function DiagnosticInfo {
    Show-Header
    Write-Host "[ Diagnostic Information ]"
    Write-Host ""

    Write-Host "Checking system WMI configuration..." -ForegroundColor Cyan
    Write-Host ""

    # Check BatteryStaticData via Get-WmiObject (CimInstance fails on this class)
    Write-Host "BatteryStaticData (ACPI)               : " -NoNewline
    if (Test-WmiClass -Namespace "root\wmi" -ClassName "BatteryStaticData") {
        Write-Host "Available" -ForegroundColor Green
    }
    else {
        Write-Host "Not available" -ForegroundColor Red
    }

    # Show design capacity resolution diagnostic
    Write-Host ""
    Write-Host "[ Design Capacity Resolution ]" -ForegroundColor Cyan

    # Test Source 1: Get-WmiObject BatteryStaticData
    Write-Host "  Source 1 - BatteryStaticData (WmiObject) : " -NoNewline
    try {
        $sd = @(Get-WmiObject -Namespace root\wmi -Class BatteryStaticData -ErrorAction SilentlyContinue)
        if ($sd -and $sd.Count -gt 0 -and $sd[0].DesignedCapacity -gt 0) {
            Write-Host "$($sd[0].DesignedCapacity) mWh" -ForegroundColor Green
        } else {
            Write-Host "Returned 0 or empty" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "Failed: $($_.Exception.Message)" -ForegroundColor Red
    }

    # Test Source 2: powercfg XML
    Write-Host "  Source 2 - powercfg /batteryreport /XML : " -NoNewline
    try {
        $xmlPath = Join-Path $env:TEMP "battery_diag_$PID.xml"
        $null = & powercfg /batteryreport /XML /OUTPUT $xmlPath 2>$null
        if (Test-Path $xmlPath) {
            [xml]$report = Get-Content $xmlPath -ErrorAction SilentlyContinue
            Remove-Item $xmlPath -Force -ErrorAction SilentlyContinue
            $batNode = @($report.BatteryReport.Batteries.Battery)
            if ($batNode -and $batNode[0].DesignCapacity -gt 0) {
                Write-Host "$($batNode[0].DesignCapacity) mWh" -ForegroundColor Green
            } else {
                Write-Host "Returned 0 or empty" -ForegroundColor Yellow
            }
        } else {
            Write-Host "Report file not created" -ForegroundColor Red
        }
    } catch {
        Write-Host "Failed: $($_.Exception.Message)" -ForegroundColor Red
    }

    # Show final resolved value
    Write-Host "  Resolved Design Capacity              : " -NoNewline
    $dcVal = Get-DesignCapacity -Index 0
    if ($dcVal) {
        Write-Host "$dcVal mWh" -ForegroundColor Green
    } else {
        Write-Host "Not found from any source" -ForegroundColor Red
    }
    Write-Host ""

    # Check Lenovo System Interface Foundation (SIF)
    # SIF is the driver package that registers root\Lenovo. Options 2 and 5
    # depend on it. We check SIF installation and namespace availability
    # independently so a partial install (SIF present but namespace broken)
    # is reported accurately rather than lumped with "not installed".
    Write-Host "[ Lenovo System Interface Foundation ]" -ForegroundColor Cyan
    Write-Host ""

    Write-Host "  SIF Installed                         : " -NoNewline
    $sifInstalled = Test-SifInstalled
    $deviceFamily = Get-LenovoDeviceFamily
    if ($sifInstalled) {
        Write-Host "Yes" -ForegroundColor Green
    }
    else {
        Write-Host "No" -ForegroundColor Red
        Write-Host ""
        if ($deviceFamily -eq "Other") {
            Write-Host "  Note: SIF is a ThinkPad-exclusive driver package." -ForegroundColor Yellow
            Write-Host "  root\Lenovo is not available on this device by design." -ForegroundColor Yellow
        } else {
            Write-Host "  SIF is required for Options 2 (Lenovo Battery Cycles)" -ForegroundColor Yellow
            Write-Host "  and 5 (Comprehensive Battery Analysis)." -ForegroundColor Yellow
            Write-Host "  Install SIF from support.lenovo.com -> Drivers & Software." -ForegroundColor Yellow
        }
    }

    Write-Host "  root\Lenovo Namespace                 : " -NoNewline
    if (Test-LenovoNamespace) {
        Write-Host "Available" -ForegroundColor Green
        
        Write-Host ""
        Write-Host "  Lenovo Classes:"
        
        Write-Host "    - Lenovo_Odometer                 : " -NoNewline
        if (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_Odometer") {
            Write-Host "Available" -ForegroundColor Green
        }
        else {
            Write-Host "Not available" -ForegroundColor Red
        }
        
        Write-Host "    - Lenovo_WarrantyInformation      : " -NoNewline
        if (Test-WmiClass -Namespace "root\Lenovo" -ClassName "Lenovo_WarrantyInformation") {
            Write-Host "Available" -ForegroundColor Green
        }
        else {
            Write-Host "Not available" -ForegroundColor Red
        }
    }
    else {
        Write-Host "Not available" -ForegroundColor Red
        Write-Host ""
        if ($deviceFamily -eq "Other") {
            Write-Host "  root\Lenovo is a ThinkPad-exclusive firmware feature." -ForegroundColor Yellow
            Write-Host "  It is not present on this device by design." -ForegroundColor Yellow
        } elseif ($sifInstalled) {
            Write-Host "  SIF appears installed but root\Lenovo was not found." -ForegroundColor Yellow
            Write-Host "  To resolve:" -ForegroundColor Yellow
            Write-Host "    1. Restart WMI service:  Restart-Service winmgmt"
            Write-Host "    2. Reinstall SIF from support.lenovo.com"
        }
        else {
            Write-Host "  SIF is not installed. This is expected — the namespace" -ForegroundColor Yellow
            Write-Host "  is created by SIF during driver installation." -ForegroundColor Yellow
        }
    }

    Write-Host ""

    # ── CDRT Odometer (Commercial Vantage) ──────────────────────────────
    # The CDRT Odometer is deployed by Commercial Vantage on top of SIF.
    # We report installation status and which CDRT fields are resolvable.
    Write-Host "[ CDRT Odometer (Commercial Vantage) ]" -ForegroundColor Cyan
    Write-Host ""

    Write-Host "  Commercial Vantage Detected           : " -NoNewline
    $cvInstalled = Test-CommercialVantage
    if ($cvInstalled) {
        Write-Host "Yes" -ForegroundColor Green
    }
    else {
        Write-Host "No" -ForegroundColor Yellow
        Write-Host ""
        Write-Host "  Commercial Vantage is required for Option 11 (CDRT Odometer)." -ForegroundColor Yellow
        Write-Host "  It deploys the CDRT MOF that adds CPU uptime, shock, and thermal" -ForegroundColor Yellow
        Write-Host "  event tracking to Lenovo_Odometer." -ForegroundColor Yellow
    }

    Write-Host "  CDRT Fields Available                 : " -NoNewline
    if ($cvInstalled -and (Test-LenovoNamespace)) {
        $cdrtData = Get-CdrtOdometerData
        if ($cdrtData.Available) {
            Write-Host "Yes" -ForegroundColor Green
            Write-Host "    - CPU Uptime    : " -NoNewline
            Write-Host $(if ($null -ne $cdrtData.CpuUptimeMinutes) { "~$([math]::Round($cdrtData.CpuUptimeMinutes / 60, 1)) hours ($($cdrtData.CpuUptimeMinutes) min raw)" } else { "Not found" }) -ForegroundColor $(if ($null -ne $cdrtData.CpuUptimeMinutes) { "Green" } else { "Yellow" })
            Write-Host "    - Shock Events  : " -NoNewline
            Write-Host $(if ($null -ne $cdrtData.ShockEvents) { $cdrtData.ShockEvents } else { "Not found" }) -ForegroundColor $(if ($null -ne $cdrtData.ShockEvents) { "Green" } else { "Yellow" })
            Write-Host "    - Thermal Events: " -NoNewline
            Write-Host $(if ($null -ne $cdrtData.ThermalEvents) { $cdrtData.ThermalEvents } else { "Not found" }) -ForegroundColor $(if ($null -ne $cdrtData.ThermalEvents) { "Green" } else { "Yellow" })
        }
        else {
            Write-Host "No" -ForegroundColor Yellow
            Write-Host "    $($cdrtData.UnavailableReason)" -ForegroundColor DarkGray
        }
    }
    else {
        Write-Host "No" -ForegroundColor Yellow
    }

    Write-Host ""
    Read-Host "Press ENTER"
}


function Get-MemoryState {
    <#
    .SYNOPSIS
    Retrieves physical memory information from Win32_PhysicalMemory.
    
    .DESCRIPTION
    Queries system memory modules and returns capacity, speed, manufacturer info,
    and detects speed mismatches between modules.
    
    .OUTPUTS
    PSCustomObject with properties:
    - TotalRAMGB: Total system RAM in gigabytes
    - ModuleCount: Number of physical memory modules
    - SpeedMismatch: Boolean indicating if modules have different speeds
    - Severity: 0 for matched speeds, 1 for mismatched speeds
    - Modules: Array of module details (Capacity, Speed, Manufacturer)
    #>
    
    $result = [PSCustomObject]@{
        TotalRAMGB = 0
        ModuleCount = 0
        SpeedMismatch = $false
        Severity = 0
        Modules = @()
        Message = ""
    }
    
    try {
        if (-not (Test-WmiClass -ClassName "Win32_PhysicalMemory")) {
            $result.Message = "Win32_PhysicalMemory class not available on this system."
            return $result
        }
        
        $modules = @(Get-CimInstance -CimSession $script:CimSession -ClassName Win32_PhysicalMemory -ErrorAction SilentlyContinue)
        
        if (-not $modules -or $modules.Count -eq 0) {
            $result.Message = "No physical memory modules found."
            return $result
        }
        
        $result.ModuleCount = $modules.Count
        $speeds = @()
        $totalBytes = 0
        
        foreach ($module in $modules) {
            try {
                $capacity = Get-SafeWmiProperty -Object $module -PropertyName "Capacity"
                $speed = Get-SafeWmiProperty -Object $module -PropertyName "Speed"
                $manufacturer = Get-SafeWmiProperty -Object $module -PropertyName "Manufacturer"
                $deviceLocator = Get-SafeWmiProperty -Object $module -PropertyName "DeviceLocator"
                
                # Parse capacity to numeric value
                [int64]$capacityBytes = 0
                if ($capacity -and $capacity -ne "Unavailable" -and [int64]::TryParse($capacity.ToString(), [ref]$capacityBytes)) {
                    $totalBytes += $capacityBytes
                }
                
                # Parse speed to numeric value
                [int32]$speedValue = 0
                if ($speed -and $speed -ne "Unavailable" -and [int32]::TryParse($speed.ToString(), [ref]$speedValue)) {
                    $speeds += $speedValue
                }
                
                $result.Modules += [PSCustomObject]@{
                    DeviceLocator = $deviceLocator
                    CapacityGB = if ($capacityBytes -gt 0) { [math]::Round($capacityBytes / 1GB, 2) } else { "Unavailable" }
                    CapacityBytes = $capacityBytes
                    SpeedMHz = if ($speedValue -gt 0) { $speedValue } else { "Unavailable" }
                    Manufacturer = $manufacturer
                }
            }
            catch {
                Log-Error "root\cimv2" "Win32_PhysicalMemory" $_
            }
        }
        
        # Calculate total RAM in GB
        if ($totalBytes -gt 0) {
            $result.TotalRAMGB = [math]::Round($totalBytes / 1GB, 2)
        }
        
        # Detect speed mismatch
        if ($speeds.Count -gt 1) {
            $uniqueSpeeds = $speeds | Select-Object -Unique
            if ($uniqueSpeeds.Count -gt 1) {
                $result.SpeedMismatch = $true
                $result.Severity = 1
                $result.Message = "Warning: Memory modules have mismatched speeds. This may impact performance."
            }
            else {
                $result.Message = "All memory modules have matching speeds."
            }
        }
        elseif ($speeds.Count -eq 1) {
            $result.Message = "Single memory module detected."
        }
        else {
            $result.Message = "Unable to determine memory speeds."
        }
        
        return $result
    }
    catch {
        Log-Error "root\cimv2" "Win32_PhysicalMemory" $_
        $result.Message = "Failed to retrieve memory information."
        return $result
    }
}


function MemoryInfo {
    Show-Header
    Write-Host "[ Memory Information - Win32_PhysicalMemory ]"
    Write-Host ""

    $memoryState = Get-MemoryState

    if (-not [string]::IsNullOrEmpty($memoryState.Message) -and $memoryState.ModuleCount -eq 0) {
        $failColor = if ($memoryState.Message -match "Failed") { "Red" } else { "Yellow" }
        Write-Host $memoryState.Message -ForegroundColor $failColor
    }
    else {
        Write-Host "Total RAM              : $($memoryState.TotalRAMGB) GB"
        Write-Host "Module Count           : $($memoryState.ModuleCount)"
        Write-Host ""

        # Determine color based on speed mismatch
        $statusColor = if ($memoryState.SpeedMismatch) { "Yellow" } else { "Green" }
        Write-Host "Speed Mismatch         : " -NoNewline
        Write-Host $(if ($memoryState.SpeedMismatch) { "Yes" } else { "No" }) -ForegroundColor $statusColor

        if ($memoryState.SpeedMismatch) {
            Write-Host "Severity               : " -NoNewline
            Write-Host "Warning ($($memoryState.Severity)/1)" -ForegroundColor Yellow
        }

        Write-Host ""
        Write-Host "[ Memory Module Details ]"
        Write-Host ""

        $moduleIndex = 0
        foreach ($module in $memoryState.Modules) {
            Write-Host "Module #: $moduleIndex"
            Write-Host ("-" * 50)
            Write-Host "Location        : $($module.DeviceLocator)"
            Write-Host "Capacity        : $($module.CapacityGB) GB"
            Write-Host "Speed           : $($module.SpeedMHz) MHz"
            Write-Host "Manufacturer    : $($module.Manufacturer)"
            Write-Host ""
            $moduleIndex++
        }

        Write-Host "[ Status ]"
        Write-Host $memoryState.Message -ForegroundColor $statusColor
    }

    Read-Host "Press ENTER"
}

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


function Get-BiosUpdateInfo {
    <#
    .SYNOPSIS
    Checks whether a newer BIOS version is available for this device by
    querying Lenovo's public per-MTM XML catalog.

    .DESCRIPTION
    Lenovo publishes a machine-readable update catalog at:
        https://download.lenovo.com/catalog/<MTM>_Win<10|11>.xml

    The MTM (Machine Type) is the first four characters of the model number
    from Win32_ComputerSystemProduct.Name (e.g. '20X8' from '20X8S06P00').

    The catalog lists all available packages for the device. This function
    finds the BIOS package entry, follows its location URL to retrieve the
    exact version string and release date, then compares against the
    currently installed BIOS version from Win32_BIOS.SMBIOSBIOSVersion.

    Returns a PSCustomObject with:
      InstalledVersion  - Version string from Win32_BIOS
      InstalledDate     - BIOS release date from Win32_BIOS
      LatestVersion     - Latest version from Lenovo catalog
      LatestDate        - Release date of the latest version
      IsUpToDate        - $true if installed >= latest
      UpdateAvailable   - $true if a newer version exists
      MTM               - Four-character machine type used for the lookup
      CatalogUrl        - The catalog URL that was queried
      Available         - $false if the check could not be completed
      UnavailableReason - Populated when Available is $false
    #>

    $result = [PSCustomObject]@{
        InstalledVersion  = "Unknown"
        InstalledDate     = "Unknown"
        LatestVersion     = "Unknown"
        LatestDate        = "Unknown"
        IsUpToDate        = $false
        UpdateAvailable   = $false
        MTM               = "Unknown"
        CatalogUrl        = ""
        Available         = $false
        UnavailableReason = ""
    }

    # ── Installed BIOS from cached system info ───────────────────────────────
    $si = Get-SystemInfo
    $result.InstalledVersion = $si.BIOSVersion
    $result.InstalledDate    = $si.BIOSDate

    # ── Extract MTM from Win32_ComputerSystemProduct.Name ────────────────────
    # Name returns the full model number e.g. '20X8S06P00'.
    # The catalog uses only the first four characters: '20X8'.
    try {
        $csp = Get-CimInstance -CimSession $script:CimSession `
            -ClassName Win32_ComputerSystemProduct -ErrorAction Stop
        if ($csp -and $csp.Name -and $csp.Name.Length -ge 4) {
            $result.MTM = $csp.Name.Substring(0, 4).ToUpper()
        }
        else {
            $result.UnavailableReason = "Could not read model number from Win32_ComputerSystemProduct."
            return $result
        }
    }
    catch {
        $result.UnavailableReason = "Win32_ComputerSystemProduct query failed: $($_.Exception.Message)"
        return $result
    }

    # ── Detect Windows version for catalog URL suffix ────────────────────────
    $winSuffix = "Win10"
    try {
        $os = Get-CimInstance -CimSession $script:CimSession `
            -ClassName Win32_OperatingSystem -ErrorAction SilentlyContinue
        if ($os -and $os.Version -match "^10\.0\.2") {
            # Build 20000+ = Windows 11
            $winSuffix = "Win11"
        }
    }
    catch { Log-Error "root\cimv2" "Win32_OperatingSystem (BiosUpdateCheck)" $_ }

    # ── Fetch catalog XML ─────────────────────────────────────────────────────
    $catalogUrl = "https://download.lenovo.com/catalog/$($result.MTM)_$winSuffix.xml"
    $result.CatalogUrl = $catalogUrl

    try {
        $response = Invoke-WebRequest -Uri $catalogUrl -UseBasicParsing `
            -TimeoutSec 15 -ErrorAction Stop
        # Decode raw bytes as UTF-8 explicitly -- Invoke-WebRequest may
        # misdetect encoding and return the UTF-8 BOM as garbage characters.
        # [System.Text.Encoding]::UTF8.GetString strips the BOM correctly.
        $catalogContent = [System.Text.Encoding]::UTF8.GetString($response.RawContent[($response.RawContent.IndexOf([byte]0x3C))..($response.RawContent.Length - 1)])
        [xml]$catalog = $catalogContent
    }
    catch {
        $result.UnavailableReason = "Failed to fetch catalog ($catalogUrl): $($_.Exception.Message)"
        return $result
    }

    # ── Find BIOS package in catalog ──────────────────────────────────────────
    # The category value in Lenovo's catalog is 'BIOS UEFI', not 'BIOS'.
    # We match on 'BIOS' as a substring to handle any future variation.
    $biosPackage = $null
    foreach ($pkg in $catalog.packages.package) {
        if ($pkg.Category -match 'BIOS') {
            $biosPackage = $pkg
            break
        }
    }

    if (-not $biosPackage) {
        $result.UnavailableReason = "No BIOS package found in catalog for MTM $($result.MTM)."
        return $result
    }

    # ── Fetch BIOS package descriptor for version and date ───────────────────
    # The catalog <location> element points to a per-package XML with full details.
    $pkgUrl = $biosPackage.location
    if (-not $pkgUrl) {
        $result.UnavailableReason = "BIOS package entry has no location URL."
        return $result
    }

    try {
        $pkgResponse = Invoke-WebRequest -Uri $pkgUrl -UseBasicParsing `
            -TimeoutSec 15 -ErrorAction Stop
        # Same UTF-8 BOM workaround as the catalog fetch above.
        $pkgContent = [System.Text.Encoding]::UTF8.GetString($pkgResponse.RawContent[($pkgResponse.RawContent.IndexOf([byte]0x3C))..($pkgResponse.RawContent.Length - 1)])
        [xml]$pkgXml = $pkgContent
    }
    catch {
        $result.UnavailableReason = "Failed to fetch BIOS package descriptor ($pkgUrl): $($_.Exception.Message)"
        return $result
    }

    # Extract version and date from package descriptor
    $latestVersion = $pkgXml.Package.version
    $latestDate    = $pkgXml.Package.ReleaseDate

    if (-not $latestVersion) {
        $result.UnavailableReason = "BIOS package descriptor did not contain a version string."
        return $result
    }

    $result.LatestVersion = $latestVersion.Trim()
    $result.LatestDate    = if ($latestDate) { $latestDate.Trim() } else { "Unknown" }
    $result.Available     = $true

    # ── Compare versions ──────────────────────────────────────────────────────
    # Win32_BIOS.SMBIOSBIOSVersion returns a string like 'R1KET50W (1.35 )'.
    # The catalog returns only the numeric part e.g. '1.35'.
    # Direct string comparison always fails because the formats differ.
    #
    # Strategy: extract the numeric version from both sides.
    #   Installed: pull the decimal number from inside parentheses if present,
    #              otherwise fall back to any decimal number in the string.
    #   Catalog:   already a plain decimal string, just trim it.
    # Compare as [version] objects so 1.10 > 1.9 correctly.
    # If either side cannot be parsed as a version, fall back to string compare.

    $installedRaw = $result.InstalledVersion.Trim()
    $latestRaw    = $result.LatestVersion.Trim()

    # Extract numeric version from installed string
    # Try parentheses first: 'R1KET50W (1.35 )' -> '1.35'
    $installedNumeric = $null
    if ($installedRaw -match '\(([\d\.]+)') {
        $installedNumeric = $matches[1].Trim()
    }
    elseif ($installedRaw -match '([\d]+\.[\d]+)') {
        # Fallback: any decimal number in the string
        $installedNumeric = $matches[1].Trim()
    }

    # Extract numeric version from catalog string (usually already clean)
    $latestNumeric = $null
    if ($latestRaw -match '([\d]+\.[\d]+)') {
        $latestNumeric = $matches[1].Trim()
    }

    # Attempt [version] comparison
    $compared = $false
    if ($installedNumeric -and $latestNumeric) {
        try {
            $vInstalled = [version]$installedNumeric
            $vLatest    = [version]$latestNumeric
            if ($vInstalled -ge $vLatest) {
                $result.IsUpToDate      = $true
                $result.UpdateAvailable = $false
            }
            else {
                $result.IsUpToDate      = $false
                $result.UpdateAvailable = $true
            }
            $compared = $true
        }
        catch { Log-Error "BiosUpdateCheck" "version comparison" $_ }
    }

    # Fallback: plain string compare (catches identical strings)
    if (-not $compared) {
        if ($installedRaw.ToUpper() -eq $latestRaw.ToUpper()) {
            $result.IsUpToDate      = $true
            $result.UpdateAvailable = $false
        }
        else {
            $result.IsUpToDate      = $false
            $result.UpdateAvailable = $true
        }
    }

    return $result
}


function Show-BiosUpdateCheck {
    Show-Header
    Write-Host "[ BIOS Update Check ]"
    Write-Host ""
    Write-Host "Querying Lenovo update catalog..." -ForegroundColor Cyan
    Write-Host ""

    $bios = Get-BiosUpdateInfo

    Write-Host "[ Installed ]"
    Write-Host "  Version      : $($bios.InstalledVersion)"
    Write-Host "  Release Date : $($bios.InstalledDate)"
    Write-Host ""

    if (-not $bios.Available) {
        Write-Host "[ Latest ]"
        Write-Host "  Could not retrieve catalog data." -ForegroundColor Yellow
        Write-Host "  Reason: $($bios.UnavailableReason)" -ForegroundColor DarkGray
        Write-Host ""
        Write-Host "  Ensure the system has internet access and try again." -ForegroundColor DarkGray
        Write-Host "  Or check manually: support.lenovo.com -> Drivers & Software" -ForegroundColor DarkGray
    }
    else {
        Write-Host "[ Latest - Lenovo Catalog ]"
        Write-Host "  Version      : $($bios.LatestVersion)"
        Write-Host "  Release Date : $($bios.LatestDate)"
        Write-Host "  MTM          : $($bios.MTM)" -ForegroundColor DarkGray
        Write-Host "  Catalog      : $($bios.CatalogUrl)" -ForegroundColor DarkGray
        Write-Host ""

        Write-Host "[ Status ]"
        if ($bios.IsUpToDate) {
            Write-Host "  Up to date." -ForegroundColor Green
        }
        else {
            Write-Host "  Update available." -ForegroundColor Yellow
            Write-Host ""
            Write-Host "  Installed : $($bios.InstalledVersion)" -ForegroundColor DarkGray
            Write-Host "  Available : $($bios.LatestVersion)" -ForegroundColor Yellow
            Write-Host ""
            Write-Host "  Download from: support.lenovo.com -> Drivers & Software" -ForegroundColor Cyan
            Write-Host "  Search for your model and filter by BIOS/UEFI." -ForegroundColor DarkGray
        }
    }

    Write-Host ""
    Write-Host "Note: Version comparison uses numeric extraction where possible." -ForegroundColor DarkGray
    Write-Host "      If the format is unrecognised, check the dates manually." -ForegroundColor DarkGray
    Write-Host ""
    Read-Host "Press ENTER"
}

