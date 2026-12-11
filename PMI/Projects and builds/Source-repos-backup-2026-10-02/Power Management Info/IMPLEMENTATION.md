# Power Management Info Preview

VB.NET / .NET 10 Windows Forms implementation based on the original Important readme.txt.

Implemented: combined battery percentage, AC/DC source, charging/low/critical state, battery saver, remaining-time estimate, active power plan, screen dimensions, battery information table, capacity health ratio, session timeline (maximum 2,000 samples), CSV export, low battery tray alerts, automatic refresh, dark/light theme, and persistent local settings.

Battery details and HTML reports use Windows powercfg. Some systems require running PMI as administrator for battery reports; errors appear in the status bar. Unknown hardware values are displayed as unavailable. Health is full charge capacity divided by design capacity, not an independent diagnostic. All reported batteries are listed, without an artificial four-battery limit. Basic live status is an aggregate rather than per-battery telemetry.

Timeline lasts for the current session; export CSV to retain it. Settings and generated HTML reports are stored in %LOCALAPPDATA%\Power Management Info. Reports remain there until the user removes them.

Calibration provides manufacturer-guidance information; it does not automate discharge. PMISync and Journey Experience are deferred because the original document does not define their behavior. No network synchronization is implemented.

Official references:
- https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getsystempowerstatus
- https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-system_power_status
- https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options

Build: dotnet build "Power Management Info.vbproj" --configuration Release

Validation: Release build passed with zero warnings/errors. Startup process smoke check performed. Live XML capacity parsing remains unverified because Windows denied report generation in the non-elevated validation session.
