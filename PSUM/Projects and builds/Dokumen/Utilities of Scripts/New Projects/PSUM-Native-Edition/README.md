# PSUM Native Edition

Power Simple Utility Management — local battery report for Windows ThinkPads.

## Vantage view

The dashboard includes a live capacity meter adapted from PSUM Check
Interrogation's `battery_meter.py` and the extracted Vantage battery-capacity
utility. Its layers show current charge, full charge capacity, and original
design capacity in Wh. Detailed mode follows the selected battery; compact
mode combines packs only when all capacity readings are present. Existing
Windows polling refreshes the meter and charging state. Missing, relative-unit,
and inconsistent readings display an explicit message. Capacity colors describe
capacity bands, not a hardware fault diagnosis. No JavaScript runtime is used.

Open **View → Vantage view…** for system/CPU/BIOS details,
battery status, Windows power plans, supported-display brightness, read-only
Lenovo BIOS settings, and JSON hardware report export. Adapted from the local
Vantage Python Edition project; it runs independently of that project's folder.
Hardware queries run in background threads and show provider errors when unavailable.
Power-plan and brightness changes require clicking Apply and are verified afterward.
**Check for Lenovo updates** requires installed SU Helper and Commercial Vantage's
System Update add-in. It requests a scan using `-autoupdate -scanonly`; review
scan progress and results in Commercial Vantage. Launch and Refresh only read data.

### Lenovo UX reference and implementation scope

Cross-checked against official Lenovo and Microsoft documentation on 2026-10-05.
Lenovo's [Commercial Vantage user guide](https://download.lenovo.com/pccbbs/pubs/t14_p14s_gen4_t16_p16s_gen2/ug/html_en/en/The_Vantage_app.html)
describes device status, hardware settings, updates, diagnostics, warranty, and
support. Features and interface layouts vary by computer model and app version.
PSUM implements a subset in Python with Tk classic widgets and ttk's clam theme.
The illustrated Device overview card has been removed from both PSUM views.

The supplied Indonesian Vantage screenshot shows **Kesehatan baterai** (Battery
health), a rounded layered bar, three centered legend rows, information icons,
and a three-dot menu. These visual details are observations from the screenshot,
not a layout specification published by Lenovo. The local extracted Vantage
source maps supplied the capacity bands and colors used by the Python meter:
Good at 80% or above, Fair at 40–under 80%, Poor at 20–under 40%, and Critical
below 20% of design capacity. These bands are capacity classifications, not
documented universal Lenovo replacement criteria or charging thresholds.

| Battery-card value | Meaning in PSUM |
|---|---|
| Current charge | Remaining stored energy in Wh |
| Full charge capacity | Reported energy capacity at full charge in Wh |
| Original design capacity | Reported original design energy capacity in Wh |
| Derived charge | Current charge / full charge capacity × 100 |
| Derived capacity health | Full charge capacity / design capacity × 100 |

The screenshot's 30.08 / 39.96 / 39.96 Wh corresponds to approximately 75.3%
derived charge and 100% capacity health. These are reference values, never
fallback telemetry. PSUM currently draws rectangular layers and left-aligned
legend rows; rounded styling, centered rows, information icons, and the overflow
menu have not been implemented. Vantage view presents provider data as readable nested fields; hardware report
export retains JSON. Separate Power/Display sections remain UX work.
BIOS settings and JSON export are PSUM features, not a claim of Vantage UI parity.

### Cake-informed device view

Reviewed Lenovo's official [Cake& foundations](https://cake.lenovo.com/foundations)
on 2026-10-07, including Color, Typography, and Spacing. The documentation describes
semantic color roles across themes, a shared type hierarchy, and consistent spacing.
PSUM adapts those principles in the Vantage view using its own blue-gray palette,
installed Segoe UI/Arial fonts, a compact spacing scale, and scoped Tk/ttk styles.
Windows High Contrast uses system colors. The classic dashboard retains its palette.

This is an independent implementation: no Cake source, branded font, graphics,
or component package is copied or bundled. Tk controls retain rectangular borders
rather than emulating Cake's pill-shaped controls. Provider values and errors appear
as readable nested fields with a selection/copy menu; export remains JSON. These
changes do not claim Cake component parity or WCAG certification.

### Official Lenovo and Microsoft references

| Feature or behavior | Documentation and scope |
|---|---|
| Vantage capabilities and model differences | [Lenovo Commercial Vantage user guide](https://download.lenovo.com/pccbbs/pubs/t14_p14s_gen4_t16_p16s_gen2/ug/html_en/en/The_Vantage_app.html) |
| Vantage service and add-ins | [Lenovo Commercial Vantage architecture](https://docs.lenovocdrt.com/guides/lcv/) |
| Battery conservation and settings navigation | [Lenovo battery charging guidance](https://support.lenovo.com/lk/en/solutions/HT103159); the article is for ideapad, so its charge limits must not be assumed for ThinkPads |
| Update scan requests | [Lenovo SU Helper reference](https://docs.lenovocdrt.com/guides/lcv/suhelper/); PSUM uses `-autoupdate -scanonly`, not an install operation |
| Read-only BIOS queries | [Lenovo WMI BIOS interface](https://docs.lenovocdrt.com/ref/bios/wmi/wmi_guide/) |
| System AC, charging, remaining life, and battery saver | [Microsoft GetSystemPowerStatus](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getsystempowerstatus); aggregate system status is distinct from individual-pack telemetry |
| Battery identity and cache invalidation | [Microsoft Battery Information](https://learn.microsoft.com/en-us/windows/win32/power/battery-information); changing battery tags requires refreshing cached information |
| Power-plan discovery and activation | [Microsoft powercfg options](https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options); `/list` and `/setactive` control Windows power schemes |
| Supported-display brightness | [Microsoft WmiSetBrightness](https://learn.microsoft.com/en-us/windows/win32/wmicoreprov/wmisetbrightness-method-in-class-wmimonitorbrightnessmethods); requires a display exposing the corresponding WMI provider |

Power-plan selection does not directly configure Lenovo firmware thermal modes.
PSUM's threshold comparison saves comparison inputs only; change actual charge
thresholds in Lenovo Vantage. Update helper completion does not by itself prove
that an asynchronous scan finished or that updates were installed.

## What it reads

1. `root\Lenovo` — `Lenovo_Battery`, `Lenovo_Odometer`
2. `root\wmi` + `Win32_Battery` — live Windows battery classes
3. An explicit unavailable state if both WMI sources fail (PSUM never substitutes sample telemetry)

Dual-battery ThinkPads (internal + slice / UltraBay / Power Bridge) are collected
as separate packs. Each `Lenovo_Battery` instance and Windows battery device
becomes its own Battery # button. Windows rows are joined by their device
`InstanceName`; an ACPI `Tag` is used only when it is unique because Microsoft
documents that separate battery devices can issue identical tags. Ambiguous
multi-pack values are left unavailable instead of being assigned by row order.
Combined remaining energy is remaining/FCC across every pack. Live Windows
updates are applied per pack, not only to the first instance.

Lenovo WMI is **not** refreshed by PSUM. Commercial Vantage writes `root\Lenovo` when this Group Policy is Enabled:

**Write battery information to WMI table**

Typical path: Group Policy Editor → Administrative Templates → Lenovo Commercial Vantage.

| Setting | Meaning |
|---|---|
| Enabled | Vantage writes battery fields into the Lenovo WMI namespace |
| Not Configured / Disabled | `Lenovo_Battery` is not updated |
| Schedule type `0` | Daily (Schedule day is ignored) |
| Schedule type `1` | Weekly (`0`=Sunday … `6`=Saturday) |
| Schedule type `2` | Monthly (`-1`=last day, `1`–`31`=day of month) |
| Schedule time | `HH:mm:ss` (example `03:15:00` = 3:15 AM) |

Users do not click Refresh in PSUM to update Lenovo WMI. Wait for the next scheduled write, or change the schedule. Windows WMI (`Win32_Battery`, `BatteryStatus`) is still live and is used only as supplement/fallback.

`Lenovo_Battery` availability and the fields it exposes can vary by ThinkPad
generation, model, firmware, and installed Commercial Vantage components. It is
not limited to newer generations. Users should check Lenovo's official
[Commercial Vantage release notes](https://docs.lenovocdrt.com/guides/lcv/whatsnew/)
for support and changes relevant to their device. PSUM treats this Lenovo WMI
source as optional and continues to use standard Windows battery telemetry when
it is unavailable.

Battery telemetry in all PSUM UIs (console, `--dialog`, `--gui`) is **read-only**.
They query `root\Lenovo` when the policy is on and never write the WMI table or
the policy key. Vantage view can explicitly apply a Windows power plan or display
brightness and request an update scan; these actions are separate from telemetry.

The Tk dashboard also offers **View → Teletext mode** as an optional read-only window.
Inspired by LtATC Python The Game, it uses a 40 × 25 character canvas, colored page
bar, and Bedstead font where available. It uses the same battery snapshot as the
classic dashboard. Select pages P100–P103 with the page selector, arrow buttons,
colored bar, or R/G/Y/B keys. F5 refreshes; Esc closes the window.

Automatic GUI polling queries only Windows `BatteryStatus` and `Win32_Battery`,
using one background worker at a time. After each completed poll, it waits
10 seconds normally or at least 30 seconds while minimized. Empty results
increase the retry delay to 20, 40, then 60 seconds; a successful poll resets it.
An already scheduled poll can still complete after minimizing. Restoring the
window does not trigger an extra query; updates resume on the scheduled poll.
The 250 ms result check only checks a local queue, not WMI. Manual Refresh keeps
its existing full-query behavior and can still take time on a slow provider.
These intervals are PSUM choices, not Windows requirements.

PSUM distinguishes an ordinary **Idle** state from **Charging paused** when live
telemetry confirms AC power, no charge or discharge flow, and a battery below
100%. It labels the pause as **thermal protection** only when the reported status
or Lenovo telemetry explicitly contains both thermal and charge-inhibition
wording. A battery temperature of 45 °C or above produces an elevated-temperature
warning. **45 °C is a PSUM display threshold, not a Lenovo firmware cutoff**, and
temperature alone never establishes that thermal protection caused charging to
stop. Conservation settings and firmware policy can also pause charging; Lenovo
documents, for example, a conservation-related [plugged-in pause at 60%](https://support.lenovo.com/au/en/solutions/ht103159-battery-charge-stops-at-60-plugged-in-not-charging-windows-ideapad).

Microsoft recommends [efficient enumeration flags](https://learn.microsoft.com/en-us/windows/win32/wmisdk/improving-enumeration-performance),
which PSUM already uses, and documents [diagnosing excessive WMI workload](https://learn.microsoft.com/en-us/troubleshoot/windows-server/system-management-components/troubleshoot-wmi-high-cpu-issues).

The GUI includes **Settings** for session-only identifier visibility, plus links to
Windows **Power & battery** and Lenovo battery guidance. Energy Saver, power mode,
and Windows battery thresholds remain Windows-owned settings; PSUM does not modify
them.

**Tools → Charge threshold comparison** adapts the entered-threshold diagnostic
from PSUM Check Interrogation. Enter start/stop percentages to compare with the
selected dashboard battery's reported percentage and live AC/charging flags.
The window follows dashboard updates without extra WMI queries. Entered values
are comparison inputs, not verified Vantage settings; PSUM never
changes charge thresholds. Unknown or conflicting flags withhold the comparison,
and a mismatch does not establish a battery or firmware fault.

**Save comparison** persists `threshold_start` and `threshold_stop` in the
`app_settings` table at `%LOCALAPPDATA%\PSUM\psum.sqlite3`, using the same path,
schema, and keys as PSUM Check Interrogation Python and WinUI 3. Opening the
comparison reads existing values without creating a database; invalid values
fall back to 40/80. Saving writes both values in one transaction and leaves
other settings and records intact. Other editions read them on their next launch.
This compatibility covers threshold preferences only: Native's observation and
calibration history remains in its separate `psum_history.sqlite3`; it does not
yet provide Check-compatible inspections, snapshots, or backup/restore.

**Tools → Check-ins and shared history** saves manual check-ins with notes of up
to 500 characters and stable UUID Evidence IDs to the shared Check database.
The viewer reads all check-ins from the Python/WinUI-compatible `checkins` table
and can filter by the selected battery. Notes and Evidence IDs appear when a row
is selected. Reopen the window after dashboard refresh to capture new telemetry;
the form holds the selected pack at opening so notes cannot move to another pack.
Record time is the save time, not proof of telemetry acquisition time.
Battery identity uses Check's SHA-256 hash of Windows ManufactureName, Name, and
DeviceID. Saving is disabled when the selected pack's DeviceID is unavailable;
raw device IDs and serial numbers are not stored in check-ins. Legacy records
without Evidence IDs receive stable IDs when the first new check-in is saved.
The shared identity follows Check's existing convention and is not a verified
physical battery serial identity. Native observations remain separate from
manual check-ins. A check-in is not a physical inspection or a safety assessment.

The viewer labels IDs as **Windows identity hashes**. The current Windows
manufacturer is displayed separately; it is never assigned to historical rows.
Changed or missing hash inputs can split one physical battery across several
hashes. Older check-ins do not store their manufacturer names, so hashes alone
cannot establish which old records belong to a particular brand or replacement.

The **Guard Events** button provides a read-only view of Application log entries
from `KyotoBlazeDev-FortemediaGuard`. PSUM neither registers that event source nor
writes, clears, or changes its events.

The Tools menu also provides an optional **Battery Repair QR** scanner. It uses
OpenCV to decode QR codes from a bounded image upload or the default camera,
outlines detected codes, and classifies decoded content as data only. PSUM never
executes QR content or opens a link automatically. Only validated HTTPS URLs can
be opened, after confirmation, and Lenovo subdomains are distinguished from
lookalike or external domains. A hostname match or decoded identifier does not
authenticate a battery, establish compatibility or safety, or validate a final
redirect destination. Failure to decode means only that no supported QR code was
found; some battery labels may use another 2D barcode symbology.

The same window manages the bundled `psum/scripts/fortemedia-guard.ps1`: **Status** is
read-only, while **Install** and **Uninstall** each require confirmation and a
Windows administrator prompt. Installation creates startup and 15-minute SYSTEM
tasks which keep `FMAPOService` disabled and stopped. Uninstall removes those tasks
but deliberately retains the disabled service setting, event source, installed
script, and audit history.

Registry (same settings as Group Policy):

```text
HKLM\SOFTWARE\Policies\Lenovo\Commercial Vantage
  feature.device-settings.power.wmi-battery              = 1   (Enabled)
  feature.device-settings.power.wmi-battery.scheduletype = 0   (daily)
  feature.device-settings.power.wmi-battery.scheduleday  = 0
  feature.device-settings.power.wmi-battery.scheduletime = 03:15:00
```

## Setup

```powershell
cd "PSUM-Native-Edition"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

`pywin32` is required and pinned in `requirements.txt` for reproducible installs.
Run PSUM as a standard user. A few Lenovo queries may be unavailable without
elevation; that is preferable to running the whole application as Administrator.
PSUM requests a UAC prompt only for the explicitly confirmed Fortemedia Guard
Install and Uninstall operations.

## Security model

- External commands receive an argument list and never use `shell=True`. Values
  passed to `powercfg` and PowerShell are type/range checked or selected from a
  fixed allowlist; do not replace these boundaries with interpolated user input.
- PSUM does not load Python `pickle` files. Do not add pickle-based imports for
  reports, settings, caches, or other data that may be supplied by a user.
- Install PSUM into a directory writable only by its owner and administrators.
  In a shared or managed deployment, ordinary users must not be able to modify
  `psum`, `psum/scripts`, the virtual environment, or any directory on PSUM's
  Python module search path. Keep generated reports and the history database in
  a separate user-writable data directory.
- Install only from the pinned dependency file. Verify packages come from the
  configured trusted index (and verify organization-provided hashes or signatures
  when available) before deployment. Review and deliberately update the pin when
  upgrading `pywin32`.
- Do not run the application or its development environment as Administrator.
  Elevate only the individual operation that requires it, and keep the elevated
  code path as small as possible.
- Before a Guard Install or Uninstall, PSUM verifies the bundled script against
  its pinned SHA-256 digest, copies it into an administrator-protected
  `%ProgramData%` directory, verifies the protected copy again, and only then
  executes it elevated. Scheduled SYSTEM tasks use the protected installed copy.

## Where to get the pieces

Use these official pages (bookmark them):

| What you need | Official link |
|---|---|
| Windows Python installer (includes Tk/GUI) | https://www.python.org/downloads/windows/ |
| Latest Python download | https://www.python.org/downloads/ |
| Tkinter GUI docs | https://docs.python.org/3/library/tkinter.html |
| Tk GUI overview | https://docs.python.org/3/library/tk.html |
| Modern Tk tutorial | https://tkdocs.com/tutorial/index.html |
| pywin32 (WMI COM bridge) | https://pypi.org/project/pywin32/ |
| Lenovo System Interface Foundation | https://support.lenovo.com/us/en/downloads/ds105970 |
| Lenovo Vantage (Microsoft Store) | https://support.lenovo.com/us/en/solutions/ht506091 |
| Lenovo battery / power Learn more | https://support.lenovo.com/solutions/ht063051-popular-topics-battery-powerboot |

Do **not** use the Windows embeddable Python zip if you want `--gui`. That package often ships without Tcl/Tk. Use the **Windows installer (64-bit)** from python.org and keep the “tcl/tk and IDLE” option checked.

## Run

From the project folder:

```powershell
python -m psum.main
python -m psum.main --raw
python -m psum.main --dialog
python -m psum.main --gui
```

`--raw` prints raw Lenovo / Windows WMI before the normalized report.
History is stored in `psum_history.sqlite3`.

Serial number and odometer system ID are **hidden by default** (only the last 4 characters are shown). Barcode is shown in full. Reveal serials only when you need them:

```powershell
python -m psum.main --show-ids
python -m psum.main --raw --show-ids
```

FRU part numbers stay visible because they are a shared spare-part code, not a unique machine serial. History does not store serials.

Capacity Health (`FCC / Design`) is never replaced by Lenovo `BatteryHealth`.
Reported battery % is never rewritten from remaining/FCC.

If remaining energy exceeds full-charge capacity, or energy fill and the reported
gauge differ by at least 15 percentage points, capacity health is **UNCERTAIN**.
PSUM preserves the reported values but withholds derived health, wear, energy fill,
and capacity-based replacement warnings until readings agree. This can occur when
live Windows data is combined with a Lenovo snapshot after a battery replacement;
it does not prove which source is wrong. Lenovo health and cycle count remain
reported snapshot values, not verified facts about a replacement battery.
The PSUM query time does not establish when Vantage updated that snapshot.

Microsoft documents [battery cache invalidation and physical battery identification](https://learn.microsoft.com/en-us/windows/win32/power/battery-information).
Lenovo documents the [Commercial Vantage policies that publish battery WMI data](https://blog.lenovocdrt.com/reporting-on-update-status-bios-level-cves-and-more/).

Battery #1 icons use the reported gauge in three even bands while discharging.
While the battery is actively charging, the plug icon remains visible at every
percentage; it changes to the full icon once charging has stopped.

| Reported % | Icon |
|---|---|
| 0–10 while discharging | Critical (`Battery error`, red cross) |
| 11–33 | Low (`Battery 2 (10%)`) |
| 34–66 | Half (`Battery 2 (50%)`) |
| 67–100 | Full (`Battery 2 (Full)`) |

### Icon credits

The battery and plug artwork is sourced from Microsoft Windows 95 OSR2 icon
resources obtained through **Windows 95 ALL ICONS v1.1** by
[Vovan29](https://www.deviantart.com/vovan29/art/Windows-95-ALL-ICONS-805656804).
The pack listing specifies [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/).
See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the complete attribution.

The help page includes an example battery-label image showing recycling and
compliance symbols. These markings apply to the pictured battery only; consult
the label on your own battery for applicable instructions. Trademark notices
for names and marks shown in PSUM are in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### AI-assisted development disclosure

Generative AI tools assisted with portions of PSUM Native Edition's development,
including code and documentation drafting, review, and problem-solving. Tools used
included Grok and OpenAI's GPT-5.6 Terra, GPT-5.6 Sol, and GPT-6 Astra. The human
maintainer directed the work, reviewed and edited AI-assisted output, and remains
responsible for the released software. Mentioning these tools does not imply their
providers' authorship, endorsement, or affiliation with this project.

Probe only:

```powershell
python -m psum.collector.lenovo_wmi
python -m psum.collector.windows_wmi
```

Tests (no WMI needed):

```powershell
python -m pytest tests
```

## Layout

```
psum/
  analysis/     health, reliability
  collector/    Lenovo WMI + Windows WMI
  models/       BatteryData, OdometerData
  main.py       console report
```

## Battery voltage

PSUM displays reported pack voltage and design voltage. Cell count and wiring
vary by battery; PSUM does not infer series count or individual cell voltages
from pack voltage.
