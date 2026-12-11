# Run elevated from an Intune System installation or administrator shell.
[CmdletBinding()]
param([string]$Payload = (Join-Path $PSScriptRoot 'payload'))
$ErrorActionPreference = 'Stop'
$version = '1.1.1'
$root = Join-Path $env:ProgramFiles 'PSUM\Business Edition'
$destination = Join-Path $root $version
$executable = 'PSUM Check - Business Edition.exe'
if (-not (Test-Path -LiteralPath (Join-Path $Payload $executable))) { throw 'Published payload is missing.' }
New-Item -ItemType Directory -Force -Path $destination | Out-Null
Copy-Item -Path (Join-Path $Payload '*') -Destination $destination -Recurse -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Uninstall.ps1') -Destination (Join-Path $root 'Uninstall.ps1') -Force
$base = [Microsoft.Win32.RegistryKey]::OpenBaseKey([Microsoft.Win32.RegistryHive]::LocalMachine, [Microsoft.Win32.RegistryView]::Registry64)
try {
    $key = $base.CreateSubKey('Software\PSUM\BusinessEdition')
    $key.SetValue('InstallPath', $destination)
    $key.SetValue('Version', $version)
    $key.Dispose()
    $uninstall = $base.CreateSubKey('Software\Microsoft\Windows\CurrentVersion\Uninstall\PSUMBusinessEdition')
    $command = 'powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + (Join-Path $root 'Uninstall.ps1') + '"'
    $uninstall.SetValue('DisplayName', 'PSUM Check - Business Edition')
    $uninstall.SetValue('DisplayVersion', $version)
    $uninstall.SetValue('Publisher', 'KyotoBlazeDev')
    $uninstall.SetValue('URLInfoAbout', 'https://github.com/KyotoBlazeDev')
    $uninstall.SetValue('InstallLocation', $destination)
    $uninstall.SetValue('UninstallString', $command)
    $uninstall.SetValue('QuietUninstallString', $command)
    $uninstall.Dispose()
} finally { $base.Dispose() }
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'PSUM Check - Business Edition.lnk'))
$shortcut.TargetPath = Join-Path $destination $executable
$shortcut.WorkingDirectory = $destination
$shortcut.Save()

