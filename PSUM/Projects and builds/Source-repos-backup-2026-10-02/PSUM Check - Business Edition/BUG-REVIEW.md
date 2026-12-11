# Pre-install bug review — 2026-10-07

## Fixed
- Blocked inspection/replacement actions during asynchronous capture so old readings cannot be saved while a new query runs.
- Reset checklist answers only after successful saves; failed saves keep technician input.
- Require a fresh capture after recording a replacement and reject reuse of the previous serial/inventory ID.
- Clear old provenance/checklist fields when a different firmware battery identity is detected.
- Preserve previous physical inspection warnings if a later hardware query fails.
- Refresh inspection due status every minute and label capture timestamps/stale readings.
- Aligned JSON diagnostic health labels with the business dashboard policy.
- Reject mismatched battery tags as well as mismatched WMI identities.
- Preserve zero remaining capacity; use charging/discharging flags for rate selection; missing flags show Unavailable.
- Resolve Windows PowerShell by its system path instead of relying on PATH search.
- Distinguish unavailable/denied WMI data from successful queries returning no battery; preserve partial-source warnings.
- Validate audit record fields and completed observations, reject semantically invalid JSON records, and block new writes when existing history is corrupt.
- Escape all textual CSV fields against spreadsheet formula interpretation.
- Require Windows 10 build 19041 or newer in the Inno installer.

## Verification
- 21 automated regression checks passed, covering battery parsing, health policy, audit persistence/validation, physical hazard priority and CSV export.
- Live read-only battery query outside the restricted tool session passed (the 22nd check); the restricted session correctly denies CIM/WMI access.
- Release build/publish passed.
- Portable application startup smoke check passed before review; a repeat check after the fixes is recorded in artifacts/startup-smoke.txt.
- Installer is compiled with Inno Setup 7.1.0; the compile log is artifacts/installer-build.log.

## Remaining verification limits
No installation, upgrade, or uninstall was performed on this computer. Installer behavior and Intune detection still need a disposable/clean endpoint test. Startup checks confirm a running process, not a complete interactive UI walkthrough. Multiple-battery hardware remains explicitly unsupported. Audit records remain local per Windows user and are not tamper-proof.

## Integration verification — 1.1.0
Reused the Interrogation navigation, live dashboard, check-in/history, stored-battery inspection/lifecycle, Lenovo snapshots, source/threshold diagnostics, reference illustrations, and SQLite backup/restore code. BusinessWorkspace is now a UserControl inside that shell. Both workspaces share readings; business maintenance alerts join the original Alerts page. Telemetry storage is isolated in BusinessEdition/telemetry.sqlite3; business audit files remain separate. Lenovo startup queries wait for telemetry initialization to finish.

36 regression checks passed, including native SQLite evidence persistence, export escaping, backup/restore safety copies, stored-battery followup scheduling, diagnostic logging, and unified business alert lifecycle rules. UI compilation passed. Release/startup verification and installer compilation are recorded in the artifacts logs. A complete interactive UI walkthrough and clean-endpoint install/upgrade/uninstall test remain outstanding.

## Layout correction (1.1.1)
Business workspace now stretches its host and scroll viewport, aligns the bounded form to the left, disables horizontal scrolling, and wraps the edition subtitle. Dashboard appends only nonempty warning lines, removing the empty space below telemetry. The 36 regression checks passed; visual confirmation at the user's display scale remains pending. Published separately to preserve the running 1.1.0 process.

