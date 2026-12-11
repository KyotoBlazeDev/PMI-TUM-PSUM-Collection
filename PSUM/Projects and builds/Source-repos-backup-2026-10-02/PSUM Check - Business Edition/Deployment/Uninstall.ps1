# Local user audit records are intentionally preserved.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$expected = [IO.Path]::GetFullPath((Join-Path $env:ProgramFiles 'PSUM\Business Edition')).TrimEnd('\')
$scriptParent = [IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
if (-not [string]::Equals($expected, $scriptParent, [StringComparison]::OrdinalIgnoreCase)) { throw 'Uninstall must run from the installed application directory.' }
if ($expected -eq [IO.Path]::GetPathRoot($expected)) { throw 'Invalid uninstall directory.' }
if (Test-Path -LiteralPath $expected) {
    if ((Get-Item -LiteralPath $expected).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Cannot uninstall through a reparse point.' }
    $links = Get-ChildItem -LiteralPath $expected -Recurse -Force | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }
    if ($links) { throw 'Cannot uninstall a directory containing reparse points.' }
    Remove-Item -LiteralPath $expected -Recurse -Force
}
$base = [Microsoft.Win32.RegistryKey]::OpenBaseKey([Microsoft.Win32.RegistryHive]::LocalMachine, [Microsoft.Win32.RegistryView]::Registry64)
try { $base.DeleteSubKeyTree('Software\PSUM\BusinessEdition', $false); $base.DeleteSubKeyTree('Software\Microsoft\Windows\CurrentVersion\Uninstall\PSUMBusinessEdition', $false) } finally { $base.Dispose() }
$link = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'PSUM Check - Business Edition.lnk'
if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link -Force }
