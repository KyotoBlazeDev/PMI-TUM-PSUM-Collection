# PSUM-PMI

Power Management Info, reconstructed as a member of the **PSUM family** from
`Important readme.txt`, originally written 12 September 2022 and last modified
6 October 2026. The source outline and historical changelog are
preserved. Inspired by BatteryInfoView; original author: Felisitas Faya Paramesthi.

## Project purpose

PSUM-PMI helps users understand their Windows battery's current condition
and changes over time, with clearly sourced readings and practical explanations.
It develops the creator's original paper concept through three goals:

- See current charge, power source, charging state, and estimated remaining time.
- Understand battery details while distinguishing Windows readings from Lenovo's
  scheduled snapshots and identifying unavailable information.
- Follow recorded observations over time and explain behavior using manufacturer
  guidance, including charge thresholds and capacity changes.

PMI (2022), now reconstructed as PSUM-PMI, uses three official documentation
sources in its current implementation:

- **Windows WMI (Microsoft):** battery inventory and hardware readings, using
  [Win32_Battery](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-battery)
  and the Windows battery WMI classes.
- **Lenovo WMI:** separately labelled Commercial Vantage battery snapshots,
  following [Lenovo battery information documentation](https://docs.lenovocdrt.com/guides/lcv/configuration/#battery-information).
- **Lenovo Cake UI:** interface foundations for the native Tkinter adaptation,
  following [Cake& documentation](https://cake.lenovo.com/foundations).

Microsoft's [GetSystemPowerStatus documentation](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getsystempowerstatus)
also supports live system power readings, and [Lenovo Battery Q&A](https://support.lenovo.com/us/en/solutions/ht509084-battery-qa)
provides supplementary battery guidance. The 2022 date identifies PMI's origin;
these references describe the current reconstruction.

## Run

Requires Windows and Python 3.10 or later with Tkinter. No third-party packages,
administrator privileges, or internet connection are required.

```powershell
python main.py
```

## Features

- **Dashboard:** a large battery indicator, grouped system status cards, and
  selected-pack details on the Power tab. The pack selector stays synchronized
  with Info. System charge remains separate from the selected battery's charge;
  missing readings and stale details are labelled explicitly.
- **Power:** live system charge, AC/DC source, charging/discharging/low/critical
  state, estimated time remaining, battery saver, and last update.
- **Stats:** minimum, maximum, and average charge from retained observations.
- **Exp:** session duration and the recorded power journey.
- **Info:** battery chemistry, capacity, voltage, and full/design capacity ratio
  when the hardware reports them, plus cycle count, current voltage, per-pack
  charging state, and charge/discharge wattage.
- **List:** up to four installed batteries; **PMISync** refreshes the local
  Windows inventory. Refresh / F5 updates system power and battery details.
  Battery details also refresh every 30 seconds after collection completes.
  It does not transmit data.
- **Timeline:** timestamped samples, a charge chart, and CSV export. The table
  shows the latest 200 samples; export includes all retained samples.
- **Calibrate:** guidance for using the manufacturer's calibration procedure.
  No forced discharge, firmware changes, or automatic hardware calibration.
- **Settings:** custom dark/light themes and all installed Tkinter themes,
  refresh interval, local recording, and screen
  resolution. Settings persist when you click Save settings.

Themes preview immediately when selected. Built-in themes are discovered from
Tkinter at runtime; on Windows these typically include `alt`, `clam`, `classic`,
`default`, `vista`, `winnative`, and `xpnative`. The custom themes are isolated
so switching back to a built-in theme preserves its standard widget appearance.

## Lenovo Cake UI adaptation

The custom Light and Dark themes follow Lenovo's current
[Cake& foundations](https://cake.lenovo.com/foundations), checked 7 October 2026.
Colors were read from the official rendered swatches in both modes: canvas,
container, primary/hover/press, text, border, warning, and error. Neutral cards
separate readings, indigo highlights actions and selection, and low/critical
charge retains both a text reading and a semantic gauge color. Refresh and Save
settings are primary actions; tabs use descriptive names. The layout uses Cake
spacing values and its 28 px page, 16 px subject, 14 px body, and 42 px hero
type roles. Rookery New is used when installed, with Segoe UI as the fallback.
The window opens at 1080 × 780 with a 960 × 740 minimum to keep cards readable.

This is a native Tkinter adaptation, not the Cake web component implementation.
ttk retains rectangular controls and cards rather than Cake's rounded corners,
blur, and translucent surfaces. No font is downloaded or bundled. Accessibility
conformance is not certified; Cake's WCAG claims apply to its own components.
Built-in Tkinter themes remain selectable independently of the Cake palettes.
The adaptation keeps telemetry collection, recording, and hardware behavior intact.

Validation: 13 existing power/inventory tests pass; native Tkinter smoke checks
render all eight pages and verify dashboard fit at the minimum window size while
switching Light → Dark → clam → vista → Dark. These checks use an isolated
in-memory settings session and do not save settings or collect battery data.

Live readings use Windows `GetSystemPowerStatus`; inventory uses
`Get-CimInstance Win32_Battery` in a background thread. System charge is an
aggregate Windows reading, while inventory is per battery. Missing values show
as unavailable, not fabricated readings. Chemistry uses Windows codes; sodium
ion and future chemistries remain Other / unreported unless supported.

Detailed telemetry uses `ROOT/WMI` battery classes, joined by unique
`InstanceName`, with basic inventory supplementation only for a single pack.
Unavailable providers do not discard readings from other classes. Cycle count
and voltage can remain available even if static capacity data fails. Wattage
and capacity in mWh require confirmed absolute units; relative or unknown
units show as not reported. Wattage is a positive magnitude with the separate
per-pack state identifying charging or discharging. Genuine zero readings are
retained, while Windows unknown sentinels are rejected.

The Info tab shows the age of battery details, flags readings older than
60 seconds, and retains the previous snapshot explicitly marked stale after a
failed refresh. A successful empty inventory clears old packs. F5 and automatic
refresh never overlap inventory requests. System power retains its independent
configured refresh interval. Provider limitations appear below the details.

Info also displays Windows chemistry (from BatteryStaticData or the single-pack
Win32_Battery fallback) and a separate Lenovo cached section with Device chemistry
and Firmware version, using the Vantage field names. Windows CIM chemistry enums
and WMI four-character chemistry codes are decoded separately; unknown text is
preserved. Lenovo firmware is shown exactly as reported, including all-zero values.
The locally observed Lenovo schema has no serial or update timestamp, so these
snapshots show age unknown and pack association unverified. They do not overwrite
Windows pack readings or enter recorded history. Missing Lenovo providers or
fields show as not reported. No Vantage policies or firmware are changed.

References: [Microsoft battery WMI chemistry](https://learn.microsoft.com/en-us/windows/win32/api/batclass/ns-batclass-battery_wmi_static_data)
and [Lenovo Commercial Vantage battery WMI](https://docs.lenovocdrt.com/guides/lcv/configuration/#battery-information).
Lenovo documents scheduled WMI snapshots, rather than live refresh on each query.

Voltage rows identify their provider and use volts: Windows Win32_Battery's
reported DesignVoltage (documented in mV) remains separate from BatteryStatus's
current voltage and Lenovo's cached DesignVoltage/Voltage. On this ThinkPad,
Windows DesignVoltage was observed matching the current reading while Lenovo
reported 11.1 V design voltage. Matching Windows values display a nominal-voltage
verification note. Lenovo decimal commas with explicit V units are normalized;
unrecognized formats remain as reported. Cached Lenovo voltage is not current
telemetry and never replaces Windows readings.

Settings are in `PSUM-PMI/Settings/settings.json`; history is in
`PSUM-PMI/data/timeline.json`. Recording defaults to on, samples once per minute
while the app is open, and retains at most 2,000 observations. Disable recording
in Settings to stop new samples; existing history remains. No telemetry is sent.
PMISync is a manual inventory refresh, not cloud synchronization.

This reconstruction does not reproduce the original README's unverified
security certification or licensing claims. The existing `license/` files are
preserved; their BSD template contains unresolved copyright placeholders.

## Verify

### Python and Tcl/Tk implementation references

Checked against official documentation on 7 October 2026, using the local
verification runtime Python 3.12.14 with Tcl/Tk 8.6.12:

- [Python Tkinter threading model](https://docs.python.org/3.12/library/tkinter.html#threading-model):
  WMI subprocess collection runs in a worker thread. Only the UI thread touches
  widgets; a queue and `after()` callbacks deliver results without waiting for
  the subprocess in a UI handler. Each container uses either pack or grid.
- [Python ttk documentation](https://docs.python.org/3.12/library/tkinter.ttk.html):
  themed widgets use `Style.configure()` and state maps; classic Text/Canvas
  widgets use their own configuration. Custom themes inherit from clam.
- [Tk 8.6 style manual](https://www.tcl-lang.org/man/tcl8.6/TkCmd/ttk_style.htm):
  state maps put specific disabled/pressed states before general active states.
  Rendering of style options depends on the selected theme's elements.
- [Tk 8.6 font manual](https://www.tcl-lang.org/man/tcl8.6/TkCmd/font.htm):
  negative font sizes request pixels; positive sizes request points. Cake type
  roles and text panels use negative sizes and the same installed-font fallback.
- [Notebook keyboard traversal](https://docs.python.org/3.12/library/tkinter.ttk.html#tkinter.ttk.Notebook.enable_traversal):
  Ctrl+Tab selects the next tab and Ctrl+Shift+Tab selects the previous tab,
  including when focus is inside a page. All pages are direct notebook children.

Python and Tcl/Tk are implementation references in addition to the three
product sources: Windows WMI, Lenovo WMI, and Lenovo Cake UI.
Run `python -m tkinter` to check your own installation and Tcl/Tk version.
The local review verified keyboard traversal, classic text fonts, theme
switching, and the 13 existing power/inventory tests.

The installed Python 3.14.7 with Tcl/Tk 9.0.4 was subsequently verified on
7 October 2026: all 13 tests, all eight pages across Light/Dark and every
installed built-in theme, minimum-size dashboard fit, and forward/backward
keyboard traversal passed. Settings now displays the active Python, Tcl, and
Tk versions. Closing the window cancels all four application refresh timers,
following the [Tcl 9.0 after documentation](https://www.tcl-lang.org/man/tcl9.0/TclCmd/after.html);
timer cancellation was also verified on the installed runtime.

```powershell
python -m unittest discover -s PSUM-PMI/tests -v
```

API references: [Windows power status](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-system_power_status)
and [Win32_Battery](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-battery).

The Power tab shows charging separately from the AC/DC source and low/critical
warnings. AC power can correctly show "Plugged in, not charging"; the app does
not infer a fault or an enabled charge threshold from that reading. Missing
charge shows "Unavailable", and an absent battery is identified explicitly.
Readings refresh at the configured interval (five seconds by default).

Official documentation checked on 6 October 2026:
- [Microsoft GetSystemPowerStatus](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getsystempowerstatus)
  reports AC/DC power, charging, and remaining charge. Unknown battery flags
  and percentages use 255; battery flag 128 means no system battery.
- [Lenovo conservation mode](https://download.lenovo.com/pccbbs/pubs/ip5_pro/html_en/en/intro_battery_mode_conservation.html)
  documents a 75–80% charge range for the models covered by that guide.
  Thresholds depend on the model; this app reports Windows status and does not
  change Lenovo settings.
