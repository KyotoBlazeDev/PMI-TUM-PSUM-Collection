#requires -Version 5.1

[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet('Enforce', 'Install', 'Uninstall', 'Status')]
    [string] $Mode = 'Status'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$serviceName = 'FMAPOService'
$taskPrefix = 'KyotoBlazeDev-FortemediaGuard'
$installDirectory = Join-Path $env:ProgramData 'KyotoBlazeDev\FortemediaGuard'
$installedScript = Join-Path $installDirectory 'fortemedia-guard.ps1'
$logPath = Join-Path $installDirectory 'events.jsonl'
$driverStatePath = Join-Path $installDirectory 'driver-state.json'
$eventSource = 'KyotoBlazeDev-FortemediaGuard'
$eventLogName = 'Application'

function Test-IsAdministrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Assert-IsAdministrator {
    if (-not (Test-IsAdministrator)) {
        throw "Mode '$Mode' requires an elevated PowerShell session (Run as administrator)."
    }
}

function Set-GuardDirectoryAcl {
    Assert-IsAdministrator
    if (-not (Test-Path -LiteralPath $installDirectory)) {
        New-Item -ItemType Directory -Path $installDirectory -Force | Out-Null
    }

    # SYSTEM and Administrators may modify Guard code/data. Standard users may
    # read and execute it but cannot replace code later run as SYSTEM.
    $acl = [Security.AccessControl.DirectorySecurity]::new()
    $acl.SetSecurityDescriptorSddlForm(
        'O:BAG:BAD:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;GRGX;;;BU)'
    )
    ([IO.DirectoryInfo]::new($installDirectory)).SetAccessControl($acl)
}

function Get-FortemediaState {
    $service = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
    $executable = Get-Item "$env:windir\System32\FMService64.exe" -ErrorAction SilentlyContinue
    $drivers = @()
    $driverInventoryAvailable = $false

    try {
        $drivers = @(Get-WindowsDriver -Online -All -ErrorAction Stop | Where-Object {
            $_.ProviderName -match '^Fortemedia$' -or
            $_.OriginalFileName -match '(?i)(fmapo|fmservice|oemxaudioextfm|amdcdmicext)\.inf$'
        } | ForEach-Object {
            [ordered]@{
                published_name = $_.Driver
                original_name = Split-Path -Leaf $_.OriginalFileName
                version = [string]$_.Version
                date = if ($_.Date) { $_.Date.ToString('o') } else { $null }
            }
        })
        $driverInventoryAvailable = $true
    }
    catch {
        # Driver inventory is supporting evidence; failure must not prevent service enforcement.
    }

    return [ordered]@{
        timestamp_utc = [DateTime]::UtcNow.ToString('o')
        computer = $env:COMPUTERNAME
        service_present = $null -ne $service
        service_state = if ($service) { [string]$service.Status } else { $null }
        service_start_mode = if ($service) { [string]$service.StartType } else { $null }
        executable_present = $null -ne $executable
        executable_version = if ($executable) { $executable.VersionInfo.FileVersion } else { $null }
        driver_inventory_available = $driverInventoryAvailable
        fortemedia_drivers = $drivers
    }
}

function Write-StateLog {
    param(
        [Parameter(Mandatory)] $State,
        [Parameter(Mandatory)] [string] $Result,
        [string] $Detail
    )

    if (-not (Test-Path -LiteralPath $installDirectory)) {
        New-Item -ItemType Directory -Path $installDirectory -Force | Out-Null
    }

    $record = [ordered]@{
        timestamp_utc = [DateTime]::UtcNow.ToString('o')
        result = $Result
        detail = $Detail
        state = $State
    }
    Add-Content -LiteralPath $logPath -Value ($record | ConvertTo-Json -Compress -Depth 6) -Encoding UTF8
}

function Write-GuardEvent {
    param(
        [Parameter(Mandatory)] [ValidateRange(1, 65535)] [int] $EventId,
        [Parameter(Mandatory)] [ValidateSet('Information', 'Warning', 'Error')] [string] $EntryType,
        [Parameter(Mandatory)] [string] $Message
    )

    try {
        if ([Diagnostics.EventLog]::SourceExists($eventSource)) {
            Write-EventLog -LogName $eventLogName -Source $eventSource -EventId $EventId -EntryType $EntryType -Message $Message
        }
    }
    catch {
        # Event Viewer integration is secondary; never prevent service enforcement.
    }
}

function Update-DriverBaseline {
    param([Parameter(Mandatory)] $State)

    if (-not $State.driver_inventory_available) {
        return
    }

    $current = @($State.fortemedia_drivers | ForEach-Object {
        '{0}|{1}|{2}' -f $_.published_name, $_.original_name, $_.version
    } | Sort-Object)
    $previous = @()

    $hasBaseline = Test-Path -LiteralPath $driverStatePath
    if ($hasBaseline) {
        try {
            $saved = Get-Content -LiteralPath $driverStatePath -Raw | ConvertFrom-Json
            $previous = @($saved.packages)
        }
        catch {
            $previous = @()
        }
    }

    # PowerShell 5.1 unwraps a single pipeline result to a scalar. Under
    # StrictMode that scalar does not expose Count, so always materialize the
    # comparison as an array before testing its size.
    $differences = @(Compare-Object -ReferenceObject $previous -DifferenceObject $current)
    $changed = $hasBaseline -and $differences.Count -gt 0
    if ($changed) {
        Write-GuardEvent -EventId 1200 -EntryType Warning -Message ((
            "The installed Fortemedia driver package set changed. Previous: [{0}]. Current: [{1}]. " +
            "FMAPOService enforcement was checked immediately."
        ) -f ($previous -join '; '), ($current -join '; '))
    }

    [ordered]@{
        timestamp_utc = [DateTime]::UtcNow.ToString('o')
        packages = $current
    } | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $driverStatePath -Encoding UTF8
}

function Invoke-Enforcement {
    Assert-IsAdministrator
    $before = Get-FortemediaState
    $result = 'already_safe'
    $detail = $null

    try {
        if ($before.service_present) {
            if ($before.service_start_mode -ne 'Disabled') {
                Write-GuardEvent -EventId 1100 -EntryType Warning -Message (
                    "FMAPOService was present with startup mode '$($before.service_start_mode)'. " +
                    "The guard is disabling it to prevent the known FMService64.exe failure."
                )
                if ($PSCmdlet.ShouldProcess($serviceName, 'Disable service startup')) {
                    Set-Service -Name $serviceName -StartupType Disabled
                    $result = 'disabled'
                    Write-GuardEvent -EventId 1102 -EntryType Information -Message 'FMAPOService startup was successfully set to Disabled.'
                }
            }

            $currentService = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
            if ($currentService -and $currentService.Status -ne 'Stopped') {
                if ($PSCmdlet.ShouldProcess($serviceName, 'Stop service')) {
                    Stop-Service -Name $serviceName -Force
                    $result = if ($result -eq 'disabled') { 'disabled_and_stopped' } else { 'stopped' }
                    Write-GuardEvent -EventId 1101 -EntryType Warning -Message 'A running FMAPOService instance was stopped by the guard.'
                }
            }
        }
    }
    catch {
        $result = 'error'
        $detail = $_.Exception.Message
        Write-GuardEvent -EventId 1300 -EntryType Error -Message "Fortemedia guard enforcement failed: $detail"
    }

    $after = Get-FortemediaState
    Update-DriverBaseline -State $after
    Write-StateLog -State $after -Result $result -Detail $detail

    if ($result -eq 'error') {
        throw $detail
    }

    [pscustomobject]@{
        Result = $result
        ServicePresent = $after.service_present
        ServiceState = $after.service_state
        ServiceStartMode = $after.service_start_mode
        DriverPackageCount = @($after.fortemedia_drivers).Count
        LogPath = $logPath
    }
}

function Install-Guard {
    Assert-IsAdministrator
    Set-GuardDirectoryAcl
    if ([IO.Path]::GetFullPath($PSCommandPath) -ne [IO.Path]::GetFullPath($installedScript)) {
        Copy-Item -LiteralPath $PSCommandPath -Destination $installedScript -Force
    }
    Set-GuardDirectoryAcl

    if (-not [Diagnostics.EventLog]::SourceExists($eventSource)) {
        New-EventLog -LogName $eventLogName -Source $eventSource
    }

    $powerShell = Join-Path $PSHOME 'powershell.exe'
    $arguments = "-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$installedScript`" -Mode Enforce"
    $action = New-ScheduledTaskAction -Execute $powerShell -Argument $arguments
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

    $startupTrigger = New-ScheduledTaskTrigger -AtStartup
    Register-ScheduledTask -TaskName "$taskPrefix-Startup" -Action $action -Trigger $startupTrigger -Principal $principal -Settings $settings -Force | Out-Null

    $periodicTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15)
    Register-ScheduledTask -TaskName "$taskPrefix-Periodic" -Action $action -Trigger $periodicTrigger -Principal $principal -Settings $settings -Force | Out-Null

    Write-GuardEvent -EventId 1000 -EntryType Information -Message (
        "Fortemedia guard was installed. It will enforce FMAPOService=Disabled at startup and every 15 minutes. " +
        "Detailed audit log: $logPath"
    )
    Invoke-Enforcement
}

function Uninstall-Guard {
    Assert-IsAdministrator
    Write-GuardEvent -EventId 1001 -EntryType Information -Message (
        "Fortemedia guard scheduled tasks are being removed. The Event Viewer source, installed script, and audit data are being retained."
    )
    foreach ($suffix in 'Startup', 'Periodic') {
        $name = "$taskPrefix-$suffix"
        if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $name -Confirm:$false
        }
    }

    Write-Host "Scheduled tasks removed. Logs and the installed script remain at '$installDirectory' for audit/recovery."
}

function Show-Status {
    $state = Get-FortemediaState
    $tasks = foreach ($suffix in 'Startup', 'Periodic') {
        $name = "$taskPrefix-$suffix"
        $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
        [pscustomobject]@{
            Name = $name
            Installed = $null -ne $task
            State = if ($task) { [string]$task.State } else { $null }
        }
    }

    [pscustomobject]@{
        ServicePresent = $state.service_present
        ServiceState = $state.service_state
        ServiceStartMode = $state.service_start_mode
        ExecutablePresent = $state.executable_present
        ExecutableVersion = $state.executable_version
        DriverInventoryAvailable = $state.driver_inventory_available
        DriverPackageCount = @($state.fortemedia_drivers).Count
    }
    $tasks
}

switch ($Mode) {
    'Enforce' { Invoke-Enforcement }
    'Install' { Install-Guard }
    'Uninstall' { Uninstall-Guard }
    'Status' { Show-Status }
}
