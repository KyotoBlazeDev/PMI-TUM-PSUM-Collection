# PowerSimple Utility Management — Python Tkinter

A **Tkinter remake** of the supplied `PowerSimple_Utility_Management.ps1`,
organized into the requested `src/`, `gui/`, and `data/` folders. The original
script defines the product: preserve its menus, screen sections, labels, data
sources and diagnostic policies, adapting console interaction to a desktop GUI.
Confirmed bugs such as the false `NoActivity` failure and unsafe instance-order
joins remain fixed. Python supplies the implementation; the original script is
not executed at runtime.

Battery Information follows the original Identity, Health, Charge State,
Electrical and Classification sections. Comprehensive Battery Analysis follows
the original Lenovo EC + ACPI capacity flow, with Windows fallback; reliability
remains its own Advanced Tools screen. Supplemental raw-source views are grouped
separately under Source Details rather than changing the original menu order.

## Run

Double-click **Launch.bat**. This workspace has a working local Python runtime
and project-local pywin32 dependency. On another Windows computer, install
Python **3.12 or newer with Tcl/Tk**, run **Setup.bat**, then **Launch.bat**.
`PSUM_PYTHON` can specify the full path to a Python executable.

```text
python -m pip install -r requirements.txt
python main.py
python main.py --demo
python main.py --smoke-test --data-dir data/smoke
python -m unittest discover -s tests -v
```

The interface starts without automatic elevation. If a provider reports access
denied, **File → Restart as Administrator** requests Windows UAC elevation.
Declining keeps the current window open. Access-denied, empty, and unsupported
providers are visible in Diagnostic Info and Error Log Viewer. Missing data is
not proof that hardware, Lenovo software, or a namespace is absent.

## Features

All 21 main and advanced menu destinations have Python/Tkinter equivalents:

Two additional source views, **Lenovo Battery Data** and **Lenovo Registry
Cache**, make 23 pages in total. The original-script comparison and verified
reference links are recorded in [RESEARCH.md](RESEARCH.md).

| Original destination | Python implementation |
| --- | --- |
| Battery Overview | Current Lenovo/ACPI telemetry, source labels, capacity health and thermal state |
| Comprehensive Battery Analysis | Per-pack classification, capacities, charge, cycles and reliability components |
| Memory Info | Module properties, total capacity and configured-speed mismatch |
| Warranty Info | Both Lenovo warranty providers with original property labels |
| Export Report | Local text/JSON diagnostics and CSV trend history |
| Deployment Readiness | Battery, cycle, memory, BIOS and CDRT check results |
| BIOS Update Check | Explicit Lenovo catalog and package XML lookup; numeric version comparison |
| Battery Static Data | Raw ACPI static properties |
| Lenovo Battery Cycles | Raw odometer and individual reported pack cycles |
| Full Charge Capacity | Source-backed paired design/full capacity and health |
| Battery Age Estimation | Original cycle/capacity models, current-pack local history slope, separate Windows history reader |
| Battery Charge Threshold | Firmware and registry provenance, validated paired threshold writes |
| Battery Calibration Policy | Per-battery persisted FCC observation state machine |
| CDRT Odometer | Uptime, shock and thermal counts plus raw provider fields |
| Diagnostic Info | Query status, errors, system/BIOS/services and cached registry fields |
| Error Log Viewer | Session/provider failures and bounded local error history |
| Battery Reliability | Original 55/20/15/10 component policy with missing-data assumptions |
| Battery Health Trend | Per-pack history, guarded regression/projection, recording interval and chart |
| About | Reference, architecture, attribution and limitations |
| PSUM Health Score | Original weighted aggregate with missing-component flags |
| Calibration Monitor Schedule | Native Task Scheduler COM status/install/remove actions |

**User / Engineer** modes control raw battery detail. Select any table row to
read its full value and provenance. F5 refreshes readings; Ctrl+S exports;
Ctrl+, opens settings. Optional automatic refresh has a 60-second minimum.
Background jobs run in isolated processes with a 120-second limit so a blocked
WMI provider cannot freeze the interface. Closing stops a running job.

## Data and behavior boundaries

- `data/psum.sqlite3` stores settings, battery-specific observations and errors.
  Other PSUM editions' databases and the original `%LOCALAPPDATA%/LenovoUtility`
  files are not modified or automatically migrated. History is retained for
  approximately three years; errors are bounded to 1,000 entries.
- Battery Health Trend automatically reads the original
  `%LOCALAPPDATA%/LenovoUtility/battery_trend.csv` when present. Its source selector
  keeps original BatteryIndex history separate from GUI local battery identities.
  All original Event values remain visible; replacement checks use cycle/design
  discontinuity, include the replacement observation, and never delete CSV rows.
  The saved `config.json` interval (for example, `09:00:00`) is displayed and used
  as the GUI recording default unless locally overridden. **Change interval**
  edits the selected source's interval: original config or GUI settings. Reading
  history does not change the original CSV/config, and new GUI observations
  continue to be recorded in SQLite rather than appended to the original CSV.
- Collection uses Python pywin32 COM/WMI and Python winreg. The Windows
  `powercfg.exe` utility is used only when the user requests capacity history.
  It is not a PowerShell dependency.
- Source property names are preserved in raw views. ACPI classes join on exact
  `InstanceName`, never list order. Relative capacities and invalid/sentinel
  values do not become mWh measurements. Pack and cell topology is not inferred.
- Health classifications preserve the original Good/Warning/Fair/Poor/Critical
  boundaries. Reliability and aggregate health are original heuristic scores,
  not physical reliability or hardware certification. Neutral missing-component
  assumptions are exposed. Entirely absent battery telemetry produces no score.
- Age estimates are usage models, not measured calendar age. Flat/improving
  history is a lower bound rather than an age estimate to average. Windows
  capacity history has uncertain historic pack identity and is not silently
  assigned to the currently installed battery.
- Registry charge settings are explicitly cached evidence of unknown age.
  They never authorize firmware writes. Manufacturer strings are reported;
  authenticity, supply-chain status, legal compliance and proprietary fleet
  procurement policy are not inferred from those strings.
- Threshold writes require unique live firmware setting names and valid
  `1 <= start < stop <= 100` values, followed by an explicit GUI confirmation.
  Both values are staged before one save. Failure stops the sequence and may
  leave firmware staging behind. Readback reports configuration, not charging
  enforcement. Passwords are masked and not stored in SQLite or reports.
- FCC validation observes capacity changes only: 5% trigger, five fully charged
  readings, six-hour spacing, 168-hour window, 2% spread, 60-day cooldown.
  It never initiates deep discharge, gauge reset, or charging. Stable observations
  do not prove a successful physical calibration. Demo telemetry is not persisted.
- The scheduled task is named **PSUM Python Calibration Monitor**, separate from
  the original PowerShell task. It runs daily at 03:15 local time with up to
  30 minutes random delay, only with the installing user's interactive token.
  It does not store Windows credentials. Installation may need elevation.
- BIOS lookup is explicit, uses HTTPS on Lenovo's download host, and handles
  unknown versions as uncomparable. It does not flash firmware.
- Exports are local and may include raw serial/device identifiers. Review before
  sharing. Nothing is uploaded by the application.

## Structure

```text
main.py                 Startup, local dependency bootstrap, monitor CLI
gui/app.py              Tkinter windows, navigation, dialogs and trend chart
src/models.py           Snapshot, battery and numeric normalization
src/providers.py        Native WMI, registry and simulated providers
src/analysis.py         Classification, thermal, age, scoring and readiness
src/details.py          Reported fields, cache diagnostics, freshness and trend fit
src/storage.py          SQLite settings/history and FCC observation policy
src/actions.py          Explicit exports, BIOS lookup, threshold and task actions
src/worker.py           Isolated background jobs
tests/test_core.py      Policy, provider, persistence and action regression tests
data/                   Local runtime database (excluded from Git)
```

See [VALIDATION.md](VALIDATION.md) for the checks performed and remaining limits.
