# Validation — 20 October 2026

## Wrapped table text

- Replaced single-line result cells with a classic Tk table that wraps all three
  columns and gives each row the height its content needs. Column headings wrap
  independently and remain visible while scrolling.
- `python tests/wrapping_smoke.py` passed at window widths **1477, 1180 and 900**.
  The About page, long unbroken identifiers, and long source descriptions stayed
  within the canvas bounds. Narrower windows produced taller rows; selection
  retained the complete value in the detail pane, and vertical scrolling reached
  the final row. No horizontal scrolling is required for the result table.
- All **40 existing tests** and the **23-page** rendering smoke check passed.

## Original saved history compatibility

- **40 automated tests passed**, covering original CSV header reordering, decimal
  commas, dotted local-time strings, events, replacement segmentation, saved
  TimeSpan intervals, corrupt/missing files, and config preservation.
- Read the actual original CSV: **67 records, one BatteryIndex group, zero parse
  errors**. Saved interval: **09:00:00**. A before/after SHA-256 comparison
  confirmed the CSV was unchanged.
- Latest validated replacement: **27 September 2026**. The corrected analysis
  includes that observation and the 20 October reading: **two observations over
  23.14 days**. Projection remains withheld; all 67 historical records and their
  original events remain available in the table.
- The original-history Tkinter page was checked for the saved interval,
  replacement events, observation count and span. All 23 pages passed the demo
  smoke check. The actual original config was not edited during validation.

## Faithful-remake correction

- **36 automated tests passed** after restoring original menu names/order,
  Battery Information sections, the distinct Comprehensive Battery Analysis
  provider flow, and Lenovo overview source priority.
- Regression tests verify that Overview can correctly report Lenovo capacity
  while Comprehensive Analysis independently reports ACPI capacity, matching the
  original screen behaviors. Windows fallback, original charge-state labels and
  firmware placeholder filtering are covered.
- All 23 pages rendered in the Tkinter smoke check. False-critical, font and
  parsing fixes remain covered. Existing runtime data was not migrated or reset.

## Original-script research pass

- **31 automated tests passed**, including the original screenshot regression
  and new field-preservation, Win32 fallback, activity/condition, collection-age,
  threshold-cache, trend fit and firmware no-op cases.
- **All 23 GUI pages** rendered in demonstration mode and with a live snapshot.
  This includes the added direct Lenovo WMI and registry-cache views.
- The live isolated-worker check returned **one battery, 17/17 available queried
  providers, and zero provider errors** on this run, then `CLEAN_TEARDOWN_OK`.
  This is one observed provider result, not a guarantee of future availability.
  No raw hardware identifiers were included in the validation console summary.
- Native collection and registry reads were read-only. Firmware writes and
  Task Scheduler mutations were not executed. The same pywin32 `releasing
  IUnknown` teardown diagnostic noted below appeared despite completed data
  collection and successful shutdown.
- Source compilation passed. External research and deliberate differences are
  documented in `RESEARCH.md`.

The remaining sections retain the earlier baseline checks and their limits.

## Passed

- **23 automated tests** using the local Python 3.12 runtime: numeric/unit
  normalization, original health and thermal boundaries, zero readings,
  malformed/non-finite values, safe ACPI identity joins, relative capacities,
  battery age models, FCC timing/cooldown/stability, SQLite persistence,
  duplicate trend suppression, simulated-data isolation, JSON export,
  threshold validation/ambiguity, numeric BIOS versions and catalog fixtures.
- Screenshot regression: Lenovo `Status=NoActivity`, 39,960/39,960 mWh and
  63 cycles produces **Good**, not Critical. Unknown activity strings no longer
  imply hardware failure; explicit reported fault words remain actionable.
- Font/layout check: explicit Tahoma widget/menu fonts avoid this machine's
  unusually wide Segoe UI rendering. All navigation titles fit their measured
  column width; the banner shows Good for the screenshot fixture, and idle
  progress has no leftover segment. All 21 pages passed the updated smoke check.
- Firmware COM **fakes** confirm both values are staged before exactly one save,
  a failed second stage never commits, and ambiguous settings never write.
- Tkinter demonstration smoke check rendered **all 21 pages** and closed.
- Live native COM collection through the **actual isolated worker and Tkinter
  event loop** returned **one battery** and **15 available providers out of 16**.
  Every page rendered with that snapshot; the temporary SQLite database was
  removed and the GUI exited with `CLEAN_TEARDOWN_OK`.
- The live providers included system/product/BIOS/OS, memory, Windows and ACPI
  battery classes, Lenovo battery/odometer, both warranty classes, and services.
- `Lenovo_BiosSetting` returned provider access denied (`0x80041003`), shown as
  unavailable rather than unsupported hardware. Initial sandbox-only COM access
  was also denied; live collection was checked outside that sandbox.
- Local `.venv/Scripts/python.exe` imports Tkinter and the project-local pywin32
  package. Source compilation passed.

## Limits

- No real firmware threshold changes, gauge reset, forced charging/discharging,
  scheduled-task registration/removal, BIOS download for installation, or BIOS
  flashing was performed. These actions were not necessary for read-only tests.
- Scheduler COM registration and real firmware method return values remain
  unverified on this hardware. Hardware charge enforcement is unverified.
- The online Lenovo catalog path was tested with XML fixtures, not a live
  catalog request. Windows `powercfg` history parsing was implemented but not
  live-verified in this session.
- The live run emitted a pywin32 `releasing IUnknown` diagnostic during COM
  teardown. Collection, page rendering and process shutdown still completed;
  that diagnostic is not proof of a clean COM implementation on every system.
- Automated widget rendering is not a complete human visual/accessibility
  walkthrough. UAC cancellation, different display scales, other battery
  hardware and other Windows/Python versions were not interactively tested.
- The rewrite intentionally exposes provider properties and derived models;
  it does not reproduce unsupported legal, authenticity, fleet-policy or
  hardware-topology conclusions from reference comments.

## Repeat

```text
python -m unittest discover -s tests -v
python main.py --smoke-test --data-dir data/smoke
python tests/live_smoke.py
```

The live smoke test only reads providers and writes a temporary local database.
Demo smoke tests never call firmware, scheduler or online lookup methods.
