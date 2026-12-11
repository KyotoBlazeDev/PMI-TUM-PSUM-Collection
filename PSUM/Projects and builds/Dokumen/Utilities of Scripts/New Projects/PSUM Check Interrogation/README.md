# PSUM Check Interrogation

PSUM is a small Windows desktop application for inspecting battery status and recording periodic battery check-ins. It reads aggregate charge and AC state through the Windows power API, enriches the result with optional WMI fields, and stores check-ins locally in SQLite.

## Features


- The original interactive five-gauge cockpit and Live / Data Sources / History / Battery Storage / Lenovo Snapshots navigation are retained. [W8 research notes](W8_RESEARCH.md) record references for future styling; the current dashboard is a battery adaptation, not an exact vehicle-display replica.
- PANEL and DISPLAY dimmers affect PSUM illumination only, with a readable 35–100% range. AUTO POLLING / INHIBIT pauses scheduled telemetry collection while manual Refresh remains available; an in-progress query may finish. These session controls do not modify Windows brightness, battery firmware, or charging limits. No automotive boost, transmission, fuel, or cruise values are simulated.

- W8-style instruments are selectable with click, Tab/Enter, or left/right arrows. Hover and selection illuminate the instrument; the amber inspection strip shows its current value, source, and explanation, with previous/next, Copy, and Details controls. Automatic telemetry updates retain the selection and refresh its explanation. Details opens Battery Info without another hardware query.

- The home dashboard includes a `GROUP V EST` meter for estimated average series-group voltage, beside pack voltage. It displays three decimal places, an estimate label, and whether the design reference comes from Windows or the Lenovo cache. The note below the instruments explains unknown cache freshness and individual-voltage limits; the 0–5 V scale is a visual reference, not a safety threshold. Instruments wrap onto additional rows on narrower windows.

- Battery Info and Data Sources show an estimated average series-group voltage. For explicitly reported lithium-ion/polymer chemistry, PSUM infers a unique 1–8S count from design voltage using a nominal 3.5–3.9 V/group window, then divides validated live pack voltage by that count. If Windows design voltage is unavailable, the current launch's Lenovo query can supply a separate cached design reference after a unique part-code match, with manufacturer and known cached-slot barcode conflicts rejected. A part-code match does not verify a physical serial identity. The reference and estimate explicitly state that Lenovo cache freshness is unknown; the PSUM query timestamp is not a cache-update timestamp. References are rematched on every live refresh and never fill live design voltage, capacities, or health. Missing, ambiguous, mismatched, or implausible inputs withhold the estimate. These are PSUM heuristics, not manufacturer topology specifications or safety thresholds; individual group voltages and imbalance remain unknown.
- View → Teletext mode opens a 40 × 25 character display with Status, Pack, Health, and Messages pages. Select pages with the dropdown, colored footer, R/G/Y/B keys, or arrow keys. F5 uses the main telemetry worker; Esc closes the window. Automatic updates share dashboard readings and expose updating/failed states. The display uses installed Bedstead when available, otherwise Consolas; no font is bundled.

- View → Battery Info shows copyable details from the current reading, including chemistry, manufacturer, reported device/part code, and manufacturer Warning (`DefaultAlert2`) / Low (`DefaultAlert1`) energy levels. Missing fields, including firmware not exposed by the current collector, remain unavailable. The dialog is a captured reading; reopen it after refresh for newer values.
- Health becomes Uncertain when remaining energy exceeds full charge capacity or derived energy fill differs from the reported system gauge by at least 15 percentage points. Health, wear, and capacity-based replacement alerts are withheld until readings agree; reported values remain visible. This is a PSUM consistency rule, not proof of a hardware fault.
- Automatic polling uses one background worker, waits at least 30 seconds while minimized, and backs off after errors or readings without live values to 20, 40, then 60 seconds. Longer selected intervals remain respected; successful live readings reset backoff. A previously scheduled read can still complete after minimizing. Manual Refresh remains immediate when the worker is free.

- Settings from File → Settings or Ctrl+,: all installed Tkinter themes plus the original PSUM cockpit theme, refresh interval, launch reminders, saved comparison thresholds, and database backup/restore. Save applies preferences immediately and persists them locally; Cancel discards edits.

- Current charge, AC/charging state, runtime estimate, capacity health, and cycle count
- Capacity health below 30% is labeled Critical; the dashboard shows a distinct replacement alert
- Optional WMI temperature and design-voltage diagnostics, with implausible live voltage flagged instead of displayed as valid
- Honest `Unknown` values when firmware does not expose a metric
- Start/stop threshold behavior diagnostics
- Manual check-ins with notes and a local history view
- Battery, state, and date filters for check-ins; result and date filters for stored inspections; battery and date filters plus side-by-side saved-record comparison for inspections and Lenovo snapshots
- Stable UUID Evidence IDs and UTF-8 text export for saved check-ins and inspections
- CSV export of the currently shown, filtered check-ins, stored inspections, and Lenovo snapshots
- Database backup and restore from the File menu, with validation and a safety copy before restore; locally synced or downloaded cloud backups can be selected for migration
- Read-only Lenovo registry check-up for the installed and retained previous batteries
- Read-only `root/Lenovo:Lenovo_Battery` query at each app launch; the latest capture for each battery on each local day appears in Lenovo Snapshots
- W8-inspired Performance gauges for the selected saved Lenovo snapshot, with raw WMI fields below; gauge scales are visual references, not safety thresholds
- Snapshot Trends view for the selected battery's saved capacity ratio and cycle count across PSUM query dates
- Saved Lenovo snapshot change flags for capacity-ratio shifts of at least 5 percentage points or cycle-count shifts of at least 50; these compare cached observations, not live readings
- Chassis-style saved WMI diagnostics with a static battery illustration and Canvas leader-line callouts for status, Lenovo health, calculated capacity health, voltage, temperature, power, and adapter; unavailable values remain explicit
- Read-only L15 Gen 2 HMM parts map highlighting the built-in battery and AC adapter while distinguishing the coin-cell battery and board variants; the reference does not diagnose hardware faults
- The HMM parts map displays this service note: “Only use a Lenovo-authorized service provider to repair your product.”
- Explicit stored-battery physical inspections with measurements, due dates, and history
- Stored-battery inspection actions shown directly in the storage list; hazard answers immediately stop measurement entry
- Per-battery inspection history viewer with safety results and measurements
- Lifecycle states and four-month inspection scheduling for healthy stored batteries
- Stored-battery reminders in F7 Alerts for overdue and next-14-day inspections; optional launch alert via "Remind at launch"
- Locale-neutral link to Lenovo's official Battery Q&A and storage guidance
- Source-aware static, dynamic, Lenovo, and user-entered battery data panel
- Stable hashed battery identity, without storing the raw device identifier in history
- No third-party runtime dependencies
- Dashboard telemetry refreshes automatically at a selectable interval from 10 seconds to 5 minutes (10 seconds by default); Refresh and F5 trigger an immediate read
- Serviam mascot tip flashcards on the Live dashboard, with previous and next controls
- The live instrument gauges, diagnostic track, and initial window size follow Tk's display scaling so the cockpit remains legible on higher-DPI screens
- Number keys 1–5 select the matching dashboard mode outside text fields; Alt+1 through Alt+5 work from text fields too
- Cockpit function keys: F1 instruments, F2 storage, F3 HMM parts map, F4 threshold diagnostics, F5 refresh, F6 history, F7 alerts, F8 data sources, F9 compact instruments, F10 check interrogation, F11 full screen; Esc closes an overlay or returns to Live
- Cockpit controls adapt W8 styling to real battery telemetry; automotive instrument values are not simulated
- Ctrl+R rereads telemetry, Ctrl+H opens history, and Ctrl+Shift+C opens the stored-battery check dialog for an eligible selected battery

## Run

Python 3.11 or newer on Windows is recommended.

```powershell
python main.py
```


The history database is stored at `%LOCALAPPDATA%\PSUM\psum.sqlite3`.
In **History** or a battery's **View History** dialog, select a saved record and choose **Export selected .txt**. In **History**, select a check-in and choose **Delete selected** to permanently remove it after confirmation. Existing records receive a stable Evidence ID when the database is first opened by this version. Exports state when original telemetry acquisition time or field sources were not stored.

## Compatibility with the WinUI 3 edition

The unpackaged **PSUM Check Interrogation WinUI 3** port uses the same `%LOCALAPPDATA%\PSUM\psum.sqlite3` file for check-ins, stored-battery inspections and lifecycle states, Lenovo daily snapshots and revisions, and app settings. Both editions use the same hashed battery identity and stable Evidence IDs. A database backup made by either current edition can be restored for the other; the `.csv` and `.txt` exports are reports, not database restore files. On a new PC, restore the SQLite backup through the target edition's backup/restore control.

Close both editions before restoring a database or moving it between PCs. If both editions run at once, each can update the same day's Lenovo snapshot row on launch. The `launch_reminders` preference, automatic refresh interval, and saved entered threshold percentages are shared through `app_settings`. Use **Save comparison** after changing thresholds to keep them for the next launch and for WinUI 3.

Both editions list battery profile IDs retained in the database even if Lenovo's registry cache no longer returns them. The Python Battery Storage list labels these **Saved history** and leaves unavailable cache values blank. Both editions label Lenovo snapshot timestamps as PSUM query times, not proof of a Vantage cache update.

## Test

```powershell
python -m unittest discover -s tests -v
```

## Design notes

Windows exposes some battery information only when the laptop firmware and driver support it. On supported Lenovo installations, PSUM reads retained Power Manager profiles under `HKLM\SOFTWARE\WOW6432Node\Lenovo\PWRMGRV\ConfKeys\Data` with `KEY_READ` and never writes to these keys. These records, including the `Battery1`/`Battery2` barcode mapping and threshold flags, may be stale. A slot association does not verify installation or automatically set the lifecycle to Installed. Refresh rereads the cache without refreshing Lenovo's underlying data. The full-charge field is explicitly a before-gauge-reset value; its ratio to cached design capacity is not current battery health. Cached capacities never fill missing live capacity values. Previously saved user lifecycle choices remain in the local database. Charge thresholds are vendor-specific, so PSUM observes threshold behavior and does not modify firmware settings.

For Windows `BatteryStaticData`, PSUM uses the read-only `Get-WmiObject` command in Windows PowerShell 5.1. On some systems `Get-CimInstance` returns `Generic failure` for this class even when the older query returns design capacity; other battery classes continue to use CIM.

The Lenovo snapshot query runs once in the background when the app starts. It keeps one visible row per battery per local day, updating that row on later launches the same day. Earlier same-day captures are retained as database revisions, and existing duplicate rows are consolidated on upgrade. The Lenovo Snapshots page shows saved values as reported by WMI, including localized units, and the time PSUM queried them. As in PSUM Native Edition, Lenovo Commercial Vantage updates `Lenovo_Battery` on its own policy schedule; PSUM query time does not establish when Vantage updated the cached values. These records do not replace live telemetry or the retained Power Manager cache. If `root/Lenovo` denies access or the class is absent, the page reports the query failure while previous snapshots remain available; PSUM does not change WMI permissions.

The page reads the current Commercial Vantage WMI battery policy from `HKLM\SOFTWARE\Policies\Lenovo\Commercial Vantage` whenever it is opened. It displays the configured schedule without treating that schedule as proof of the last WMI update. PSUM never changes the policy.

The four-month stored-battery reminder adapts Lenovo's guidance for systems in long-term storage to batteries explicitly marked Stored in PSUM. An incomplete inspection is due again in seven days by PSUM's own rule. These reminders are in-app only, appear when PSUM is open, and do not establish that a battery is safe to use or store.
