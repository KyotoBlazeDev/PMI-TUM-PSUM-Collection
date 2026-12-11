# PSUM C Edition

Native Win32 C implementation of Power Simple Utility Management for Windows ThinkPads.

It queries live Windows battery classes plus optional Lenovo_Battery and
Lenovo_Odometer classes in root\Lenovo. Lenovo fields are cached Vantage
snapshots, refreshed on Vantage's own schedule. PSUM never writes WMI,
requests a Vantage refresh, or changes battery policy.
Cached Lenovo fields are attached when serials uniquely match, or each provider has
one pack and a serial is unavailable; live
Windows measurements remain authoritative. If Windows has no packs, Lenovo
snapshots are shown as a fallback.
The collector checks class availability and retries enumeration timeouts for
up to 30 seconds per query. Connection and query setup can take longer.
Battery chemistry supports the Windows CIM enumeration and four-character
battery-driver codes. Known codes are shown as readable names; unfamiliar values
are preserved so future battery types are not mislabeled.

## Build

Install the Visual Studio 2022 **Desktop development with C++** workload, then run:

```bat
build.bat
```

Alternatively, from an x64 Visual Studio Developer Command Prompt, use NMAKE:

```bat
nmake                 rem optimized build\psum.exe
nmake debug           rem debug build\psum_debug.exe
nmake test            rem run the regression suite
nmake clean           rem remove Makefile-generated outputs
```

Launch `build\psum.exe`. Press F5 to refresh. Serial numbers are masked by default;
use Settings to reveal them for the current session. The Battery report button runs
the built-in Windows `powercfg /batteryreport` command and opens the resulting HTML.

The interface includes battery-pack selection, live charge state, a percentage
meter, capacity health (`full charge / design`), uncertainty detection when the
reported gauge differs from energy fill by at least 15 points, copyable reporting,
and Windows high-contrast-compatible system colors.

The bundled battery assets are compiled into the executable. The selector and
window icon change between charging, full, half, low, critical/error, unknown,
and no-battery states.

## Credits

PSUM C Edition is developed by KyotoBlazeDev. Battery and plug icon artwork is
derived from Microsoft Windows 95 OSR2 resources via *Windows 95 ALL ICONS v1.1*
by Vovan29 (CC BY-ND 4.0 pack). Microsoft and Windows are trademarks of the
Microsoft group of companies.

Battery refreshes run on a background worker so the window remains responsive
while WMI is busy. Controls wrap when the window is resized to a narrow width.
Run `tests\run.bat` to check responsiveness with a simulated slow provider,
duplicate refresh handling, completion, closing during refresh, and narrow layout.

### Snap Layout troubleshooting

The confirmed cause of the observed Snap Layout problem was StartAllBack's custom
taskbar, which can interfere with Windows 11 Snap Layouts. This behavior is outside
PSUM. If it occurs, temporarily disable StartAllBack's taskbar customization or
switch back to the native Windows taskbar.

## Replaced batteries

Lenovo Commercial Vantage can leave the old `Lenovo_Battery` snapshot in WMI after
a physical replacement. PSUM compares the Lenovo and Windows serial identities. If
they differ, cached Lenovo health and cycle values are excluded automatically while
current Windows capacities and charge data remain visible. Ambiguous multi-pack
identities prevent merging cached fields into Windows packs.
The **Battery replaced (ignore Lenovo cache)** switch suppresses cached health
and cycle values for the current session, including Lenovo-only fallback data.

## Local JSON history

Every successful refresh appends one UTF-8 JSON record per battery to:

```text
%LOCALAPPDATA%\KyotoBlazeDev\PSUM C Edition\history.jsonl
```

JSON Lines is used so each observation is independently valid and earlier history
survives an interrupted final write. Records have `schema_version: 1` and contain
the UTC timestamp, pack ordinal, source category, state, charge and capacity
measurements, calculated health, cycles, electrical readings, unit mode, and the
replacement-detected flag. PSUM never stores serial numbers, barcodes, FRUs,
manufacturer names, or raw WMI payloads in history.


