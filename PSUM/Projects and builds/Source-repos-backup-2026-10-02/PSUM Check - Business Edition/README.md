# PSUM Check – Business Edition

An unpackaged WinUI 3 battery maintenance workspace for IT technicians. Reuses the navigation, dashboard, battery storage, telemetry history, Lenovo snapshots, source details, keyboard shortcuts and backup/restore implementation from the sibling PSUM Check Interrogation WinUI 3 project. The Business workspace adds IT asset tracking, inspections, immutable business audit records, due dates and replacement history. No charge-control or vendor-registry writes.

## Workflow
Capture a battery reading, enter an asset tag and label-based provenance, complete five physical observations, and record an inspection. Default interval is 90 days, adjustable from 1–365. Hazardous observations make the inspection due immediately and take precedence over capacity advice. Record replacements with a new battery inventory ID and ticket; this starts a new trend/inspection lifecycle. History preserves previous observations. CSV and JSON include all stored events, timestamps, machine and Windows operator.

Healthy >=80%; Watch 70–<80%; Degraded 50–<70%; Critical <50%. These are application policy thresholds, not manufacturer safety limits. Unknown capacity remains Unknown. Capacity health is FCC/design; it does not certify physical safety. Historical trend compares recorded readings within the current battery lifecycle; there is no background service, cloud inventory, or automatic fleet collection.

Data lives in `%LOCALAPPDATA%\PSUM\BusinessEdition\events` as one JSON file per event. Writes use a flushed temporary file and rename without overwriting existing records. Corrupt records produce an error rather than being silently skipped. This is app-level append-only history, not tamper-proof storage; Windows account identity is not independently authenticated. Back up or centrally collect exports under organizational policy. Uninstall preserves these user records.

## Build and enterprise deployment
Requires Windows and a .NET/WinUI-capable build environment. From this directory:

    dotnet publish "PSUM Check - Business Edition.csproj" -c Release -p:Platform=x64 -r win-x64 -p:PublishReadyToRun=false

The publish folder includes the .NET and Windows App SDK runtimes and WinUI resources. No MSIX identity is required. Package the entire folder, not only the executable. Other RID profiles remain available, but the installer recipe targets x64.

Compile `Deployment/BusinessEdition.iss` with Inno Setup 7 after publishing (default path is the x64 profile publish folder). An alternate source folder can be specified with `/DPublishDir=...`. Installer version and project version must be bumped together for releases. Sign the executable and installer under your organization's release policy.

Silent install:

    PSUM-Business-Setup-1.1.1-x64.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-

Silent uninstall:

    "C:\Program Files\PSUM\Business Edition\unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART

Intune: package installer using the Microsoft Win32 Content Prep Tool; use System install behavior and the above commands. Detect 64-bit HKLM `Software\PSUM\BusinessEdition`, string value `Version` >= `1.1.1`, or use `Deployment/Detect-Intune.ps1` for version plus executable checks. Require x64 Windows 10 19041 or newer. Validate on a clean endpoint before rollout.

## Research and design limits
- [Microsoft battery information](https://learn.microsoft.com/en-us/windows/win32/power/battery-information-str): FCC/design estimates wear; capacity may use relative units; unsupported cycle counts can return zero. This inherited WMI reader labels capacity as reported units and treats zero cycles as unavailable.
- [Battery query information](https://learn.microsoft.com/en-us/windows/win32/power/battery-query-information-str): temperature is tenths Kelvin, optional readings can be unavailable, and battery unique IDs are internal tracking data. WMI fallback identity is hashed and may not distinguish identical replacements; explicit replacement records reset the trend.
- [Unpackaged WinUI deployment](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/unpackage-winui-app): use WindowsPackageType=None and self-contained runtime deployment.
- [Intune Win32 deployment](https://learn.microsoft.com/en-us/intune/app-management/deployment/add-win32): silent commands, install context, and registry/custom detection support enterprise deployment.

Multiple batteries or conflicting WMI identities are deliberately reported as unsupported rather than combining unrelated readings. Manufacturer/model/serial/FRU are technician-entered label evidence; they are not presented as firmware-verified. Inspection schedules and history are per Windows user on this endpoint. A shared fleet database, policy administration, signed audit trail and per-battery native IOCTL enumeration are future scope.

### PowerShell deployment bundle
`artifacts/PSUM-Business-1.1.1-x64.zip` contains the published payload and silent deployment scripts when built in this workspace. Extract before use. Run under 64-bit PowerShell as System/admin:

    powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File Install.ps1

This installs under `Program Files\PSUM\Business Edition\1.1.1`, creates a Start Menu shortcut and registers the version/detection key plus Apps & Features uninstall entry. Upgrades install separate version folders; uninstall removes the application folder and keeps per-user inspection records. Use the same detection script as above. Silent uninstall for this bundle:

    powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "C:\Program Files\PSUM\Business Edition\Uninstall.ps1"

Use either PowerShell deployment or the Inno recipe consistently; do not mix installer ownership on an endpoint. Deployment scripts are supplied for endpoint validation; this development machine has not been installed or uninstalled.

Verification: `dotnet run --project Verification/Verification.csproj` exercises policy boundaries, missing/multiple/conflicting batteries, temperature conversion, physical hazard precedence, record persistence and overwrite protection, corrupt audit handling, and CSV escaping.


## Developer attribution
Company/author: KyotoBlazeDev, inherited from the local Interrogation and WinUI PSUM projects. [GitHub developer profile](https://github.com/KyotoBlazeDev). GitHub repository search on 2026-10-07 confirmed this account owns [ThinkPad Utility Management](https://github.com/KyotoBlazeDev/ThinkPad-Utility-Management), but did not find a public PSUM repository. The profile URL is developer attribution, not a verified PSUM source repository. No unverified personal name was added. The project uses the MIT license selected by the owner, with KyotoBlazeDev as the copyright holder.

The executable and assembly expose product name, description, company and version 1.1.1; the installer exposes the same publisher and product metadata. The app footer shows its assembly version and developer link. This metadata does not provide a code-signing identity.

## License

MIT License. See [license.txt](license.txt). The interactive installer displays the license, and all deployment payloads include it. Third-party runtime components retain their own license terms.


## Inno Setup installation logs
The Inno installer automatically creates a uniquely named log in the executing account's TEMP directory (`SetupLogging=yes`). `UninstallLogging=yes` enables automatic logs for uninstall launched from Apps & Features/Add or Remove Programs; direct uninstaller commands need `/LOG` or `/LOG="filename"`. For Intune/System deployment this is the System account's TEMP, not the signed-in user's TEMP. These are deployment diagnostic logs, separate from the application's inspection audit history.

Choose a predictable log path using `/LOG="filename"`. Create its parent directory first; an existing log is overwritten and an unwritable path aborts installation/uninstallation. Example from an elevated PowerShell session:

    New-Item -ItemType Directory -Force -Path 'C:\ProgramData\PSUM\Logs' | Out-Null
    .\PSUM-Business-Setup-1.1.1-x64.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /LOG="C:\ProgramData\PSUM\Logs\install.log"

Uninstall with an explicit log:

    & 'C:\Program Files\PSUM\Business Edition\unins000.exe' /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG="C:\ProgramData\PSUM\Logs\uninstall.log"

See the official [SetupLogging](https://jrsoftware.org/ishelp/topic_setup_setuplogging.htm), [UninstallLogging](https://jrsoftware.org/ishelp/topic_setup_uninstalllogging.htm), and [command-line logging](https://jrsoftware.org/ishelp/topic_setupcmdline.htm) documentation. These directives apply to the Inno installer, not the alternate PowerShell deployment scripts.


## Application diagnostic logs
Use **Open diagnostic logs** in the app to open `%LOCALAPPDATA%\PSUM\BusinessEdition\logs`. Diagnostics cover startup/version, battery-query availability and categorized warnings, audit load/save outcomes, exports, closing, and unhandled exceptions. Each entry has a UTC timestamp, process ID and session ID. Logs rotate at roughly 2 MB and retain up to 20 files; older diagnostics are removed automatically.

Diagnostic logs do not record inspection notes, asset tags, operator identity, serial numbers, firmware battery IDs or export paths. Exception details contain types, HRESULTs and method frames; raw exception messages and source file paths are omitted. WMI warnings use fixed categories instead of raw provider messages. Logging failures do not block the app's normal work. The inspection audit history is stored separately and is not subject to diagnostic log retention. Logs remain on this computer; nothing is uploaded automatically.

Installer logs diagnose installation; application logs diagnose runtime failures. When reporting a bug, provide the relevant diagnostic log plus the steps that reproduce it. Some native/process crashes may happen before managed exception handlers can write a final entry.

## Integrated Interrogation features (1.1.1)
The application starts in the Business workspace. The reused navigation also provides Live telemetry, Check-in, Telemetry history, Battery Storage, Lenovo Snapshots, HMM Parts Map, Alerts, Data Sources & Thresholds, Backup & Restore, and About. The original dashboard cards, selectable refresh interval, reference illustrations, filters, comparison tools, keyboard shortcuts and export flows are retained. Business and live telemetry share fresh battery readings; explicit Business captures are recorded in the business audit trail. Alerts combine the original stored-battery/service alerts with Business due inspections and physical hazards.

All inherited SQLite data is stored separately at `%LOCALAPPDATA%\PSUM\BusinessEdition\telemetry.sqlite3`. The original `%LOCALAPPDATA%\PSUM\psum.sqlite3` is not automatically read, migrated, overwritten or deleted. Restore can explicitly load a compatible backup into the Business Edition telemetry database after confirmation and safety backup. Telemetry history retains the original confirmed deletion feature; Business audit events remain append-only and separate. The SQLite Backup & Restore page covers telemetry/check-ins, stored-battery inspections and Lenovo snapshots only. Export JSON from Business workspace to preserve Business audit events.

Lenovo cache features remain read-only toward hardware, firmware and vendor registry keys; availability depends on installed drivers, policy and WMI permissions. Missing Lenovo data leaves saved snapshots accessible. The HMM image is specifically a ThinkPad L15 Gen 2 parts reference, not a generic diagram of every business device. Inherited pages and background queries use the Business Edition diagnostic logger. MIT licensing, icon, installer logging, metadata and Intune detection remain integrated.
