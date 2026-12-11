# Fortemedia guard

`fortemedia-guard.ps1` detects the Fortemedia audio stack and automatically
keeps `FMAPOService` stopped and disabled. It does not remove driver packages or
change the global Windows Update driver policy.

Check the current state without making changes:

```powershell
powershell.exe -NoProfile -File .\scripts\fortemedia-guard.ps1 -Mode Status
```

Install the guard from an elevated PowerShell window:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\fortemedia-guard.ps1 -Mode Install
```

Installation copies the script to
`%ProgramData%\KyotoBlazeDev\FortemediaGuard`, immediately enforces the safe
state, and creates two SYSTEM scheduled tasks. One runs at startup and the other
runs every 15 minutes. Results are appended as JSON Lines to `events.jsonl` in
the same directory.

Meaningful changes are also written to **Event Viewer > Windows Logs >
Application** with source `KyotoBlazeDev-FortemediaGuard`. The guard records
installation and removal, service re-enablement, service stopping, Fortemedia
driver-package changes, and enforcement failures. Successful no-change checks
are intentionally omitted from Event Viewer to avoid heartbeat noise.

Event IDs are:

- `1000`: guard installed
- `1001`: guard scheduled tasks removed
- `1100`: FMAPOService found re-enabled
- `1101`: running FMAPOService stopped
- `1102`: FMAPOService successfully disabled
- `1200`: Fortemedia driver package set changed
- `1300`: enforcement failed

Remove the scheduled tasks while retaining the audit log and installed copy:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\fortemedia-guard.ps1 -Mode Uninstall
```

The guard deliberately leaves Fortemedia INF packages untouched. This avoids
silently removing AMD/Realtek microphone dependencies while still preventing
the known-crashing service from running.

Uninstallation deliberately retains the registered Event Viewer source so
historical events continue to render correctly.
