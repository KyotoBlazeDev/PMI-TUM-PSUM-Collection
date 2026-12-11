# C Edition porting notes

Source inspected: `Utilities of Scripts/New Projects/PSUM C Edition/psum`,
including `main.c`, `psum.h`, the models, collectors, health analysis and collection
orchestration. Existing source documentation was used as reference material.

| C implementation | C# implementation |
| --- | --- |
| `psum.h`, `models/battery.c` | `models/BatteryData.cs`, `models/BatterySnapshot.cs` |
| `models/chemistry.c` | `services/BatteryChemistry.cs` |
| `analysis/health.c` | `services/BatteryHealthAnalyzer.cs` |
| `collector/Windows_wmi.c`, `collector/lenovo_wmi.c`, `automation/collect.c` | `services/BatteryCollector.cs` |
| `collector/wmi.c` | `services/WindowsWmiQuery.cs`, `services/WmiRow.cs` |
| `GetSystemPowerStatus` in `automation/collect.c` | `services/SystemPowerReader.cs` |

The C `system.c`, `quality.c` and `odometer.c` model files are placeholders.
Odometer cycles are implemented in the Lenovo collector. The generic C
`battery_merge` helper is not used by `collect_all`; the C# port follows the actual
identity-aware orchestration rather than exposing an unsafe general merge.

## Collection and units

The form calls `await new BatteryCollector().CollectAsync()` on opening and on
Refresh/F5. Overlapping refreshes are suppressed. Each collection builds a new
snapshot and runs WMI on a background worker. No provider methods are invoked to
change battery policy or force a Vantage refresh. Collection does not write history.

Live Windows data comes from `ROOT\WMI`: `BatteryStaticData`,
`BatteryFullChargedCapacity`, `BatteryStatus`, `BatteryCycleCount`, and
`BatteryTemperature`. Rows match by instance name, or by an unambiguous tag when
the instance name is missing. `ROOT\CIMV2:Win32_Battery` supplies basic fallback
readings, supplementing a live result only when each source reports one pack.
Up to eight packs are retained, matching the C limit.

Optional `ROOT\Lenovo:Lenovo_Battery` and `Lenovo_Odometer` expose cached data.
Unique, case-insensitive serial matches permit supplementation. When each provider
reports one pack and a serial is missing, cached metadata is allowed but the FRU
is stored separately as `CachedLenovoFru` (unverified). Conflicting serials reject
the cache. Windows cycle counts take precedence. Cached capacities never replace
missing live capacities. Lenovo-only fallback is explicitly identified in the
snapshot warning and source.

Missing measurements are null instead of C's -1 sentinel, so negative discharge
power and below-zero temperatures remain valid. Windows mWh, mV and mW become
Wh, V and W; temperature is converted from tenths of kelvin to Celsius. Known
Windows unknown-value sentinels are suppressed. Relative capacity mode suppresses
Wh, W and capacity health. Lenovo's original magnitude heuristics are retained:
energy above 200 and voltage above 100 are divided by 1000, absolute power above
200 is divided by 1000, and temperature above 200 is converted from tenths kelvin.
These heuristics are provider-dependent and should be validated on other hardware.
Win32 `Name` is not presented as a manufacturer, since it can be a device name.

Health classification preserves the C thresholds: GOOD at 80% capacity, DEGRADED
at 60%, otherwise WORN. Capacity is full/design; wear never goes below zero.
Energy fill outside 0–100%, or disagreement of at least 15 percentage points with
the gauge, produces UNCERTAIN and hides calculated percentages. This classification
describes reported capacity, not a physical battery safety diagnosis.

## Differences and remaining work

The WMI adapter uses built-in Windows COM Automation, avoiding a new package
dependency. Unlike C's bounded enumeration retry loop, Automation enumeration has
no enforced 30-second deadline. `CollectAsync` keeps the caller responsive, but
cancellation only stops between queries and cannot interrupt an active COM call.
A stalled provider can therefore leave a refresh pending. Do not block the UI on
the synchronous `Collect` method. Optional-provider COM errors are retained as
namespace/class/HRESULT diagnostics, without raw battery identifiers.

The Automation result collection is rewindable because .NET's COM enumerator can
call Reset; the native C forward-only query flag caused enumeration failures in
the managed adapter during live validation.

System charge and runtime are aggregate values and are never assigned to individual
packs. Snapshot records contain mutable battery models; consumers should treat a
published snapshot as read-only. Battery identifiers are present in memory; any
future UI should preserve the C Edition's default masking behavior.

The Commercial Vantage screenshot supplies a field reference, not live test data.
Manufacture date and first-use date are absent from the inspected C model and are
not invented by this port. Vantage's positive wattage display differs from PSUM's
signed discharge power. Its runtime corresponds to a system-level estimate here.

The Windows Forms details view now integrates the services with manual refresh,
pack selection, masked identifiers, source labels and system-level power readings.
Closing cancels pending work between queries without waiting on an active COM call.
Automatic refresh now defaults to 30 seconds, with manual/15/30/60/300-second
choices persisted in local settings. The interval begins after each refresh
finishes, preventing queued or overlapping WMI work. A one-second UI timer also
labels readings stale after the greater of 60 seconds or twice the chosen interval.
This age reflects collection time, not the age of Lenovo's underlying cache.
Unavailable telemetry is labelled explicitly.

`LocalBatteryStore` writes one schema-version-1 JSON Lines record per pack after
a nonempty refresh. Explicit scalar fields exclude serials, FRUs, barcodes,
manufacturer names, diagnostics and free-form provider text. Pack ordinals are
local to each snapshot and must not be treated as stable identities across battery
replacement or reordering. Full-capacity trends should account for this limitation.
The active file rotates at approximately 5 MB with one previous file retained.
Settings use a temporary file and replacement; malformed or inaccessible settings
fall back to defaults with a visible message. Write failures do not hide telemetry.
Storage paths and controls are documented in the README. The store serializes
appends within one instance; multiple running app instances can encounter file
contention, which is reported as a storage failure.

History `state` is one of `charging`, `discharging`, `idle`, `unknown`, or
`inconsistent`. `idle` requires both live charging flags to be present and false;
missing flags remain `unknown`, while simultaneous true flags are retained as
`inconsistent`. Settings and history errors are tracked separately so saving a
preference cannot hide an unresolved history-write failure.

Not ported: native `main.c` COM startup (managed Windows Forms retains its existing
entry point), the complete `ui/app.c` feature set, icons,
battery-report launching, replacement override, and history charts.
The unrelated ForteMedia guard script is outside the battery port.

## Validation

The dependency-free console regression runner uses fixture WMI rows to exercise
pack matching, duplicate identities, replacement handling, relative units, unknown
sentinels, chemistry, formatted numbers, health thresholds, fallback and cancellation.
`--live` separately tests the real COM adapter and prints only source and telemetry.

Validated on 2026-09-20: all 22 fixture checks passed, and the application built
without warnings or errors. A live check outside the restricted sandbox found one
pack with both Windows and Lenovo providers available: 38% charge, 36.94 Wh
full-charge capacity and Charging state. The restricted sandbox returned WMI
access-denied errors; this is distinct from provider unavailability in a normal
desktop process. These readings are observations, not embedded sample values.
