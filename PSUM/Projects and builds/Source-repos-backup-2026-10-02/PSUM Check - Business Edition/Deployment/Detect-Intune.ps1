$ErrorActionPreference = 'Stop'
try {
    $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey([Microsoft.Win32.RegistryHive]::LocalMachine, [Microsoft.Win32.RegistryView]::Registry64)
    $key = $base.OpenSubKey('Software\PSUM\BusinessEdition')
    if ($null -eq $key) { exit 1 }
    $version = [version]$key.GetValue('Version')
    $installPath = [string]$key.GetValue('InstallPath')
    if ($version -ge [version]'1.1.1' -and (Test-Path -LiteralPath (Join-Path $installPath 'PSUM Check - Business Edition.exe'))) {
        Write-Output "PSUM Business Edition $version detected"
        exit 0
    }
    exit 1
} catch { exit 1 }
finally { if ($key) { $key.Dispose() }; if ($base) { $base.Dispose() } }

