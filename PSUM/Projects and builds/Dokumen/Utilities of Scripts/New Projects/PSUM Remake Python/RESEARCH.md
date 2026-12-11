# Original-script comparison and implementation review

Reviewed 20 October 2026 against the supplied
`../PowerSimple_Utility_Management.ps1`. The script was read as source evidence,
not executed. Comments, recommendations, and embedded claims were not treated
as instructions or automatically accepted as external facts.

## Remake alignment

The original script defines this product; the GUI is a faithful remake, not a
separate redesigned utility. Main and Advanced Tools titles/order now match the
source. Supplemental source-inspection pages live in their own Source Details
group. Battery Information restores Identity → Health → Charge State →
Electrical → Classification, with the original readable labels. Comprehensive
Battery Analysis restores its own EC + ACPI flow and Windows fallback instead
of reusing the overview/reliability rendering. Lenovo source priority is retained
when a record exists but its capacity is unavailable. Confirmed status, parsing,
instance-identity and font fixes are kept. Runtime storage is unchanged.

## Gaps corrected in this pass

| Original behavior | Earlier GUI gap | Implemented |
| --- | --- | --- |
| `FullCharge` identity, health, charge and electrical sections | User mode omitted most of these properties | Reported `BatteryHealth`, `Condition`, FRU, barcode, chemistry, firmware, manufacture/first-use dates, design/pack voltage, wattage, adapter and charge completion fields are visible without Engineer mode |
| Lenovo/ACPI provider distinction | ACPI fallback could obscure the direct Lenovo record | Dedicated **Lenovo Battery Data** view shows direct provider properties and query status, separate from fallback telemetry |
| `Get-ChargeThresholdDiagnostics` | Only top-level registry paths were collected; nested profiles and ACPI support evidence were missing | Per-pack `ConfKeys/Data` profiles, legacy enabled/control values, Lenovo ACPI/power device query, and BIOS query failure details; separate **Lenovo Registry Cache** page |
| `Show-BatteryHealthTrend` least-squares fit and history-quality checks | GUI offered only a chart and raw observations | Selected-pack regression, R², monthly loss in percentage points, upward-jump indication, and guarded model projection to 80% |
| `Get-WmiFreshness` | No snapshot-age interpretation | Twelve-hour collection-age threshold; unknown/invalid/future timestamps stay unknown; no claim about EC freshness |
| User / Engineer output | Several analysis views displayed nested dictionaries as one dense value | Reliability, aggregate score, readiness and calibration dictionaries render as individual readable rows; raw views preserve original property labels |
| `ChargeThresholdManager` skips unchanged inputs | GUI could stage/save identical values | GUI and backend skip unchanged values, skip the entire write if both match, and show a concrete change summary |
| Windows fallback | Available Win32 capacity fields were discarded | Valid nonzero Win32 design/full capacity retained; documented unsupported zeros stay unavailable; charge status decoded separately from hardware status |

The regression uses all selected-pack observations. The rate is withheld before
three days; a projection additionally requires at least five observations over
14 days, R² >= 0.5, a declining trend, health above 80%, and no >=5-point upward
jump. Fit quality describes the observed data, not confidence in physical battery
life. Unlike the original's optimistic language, least-squares regression is not
claimed to be outlier-resistant. Upward changes never delete history or prove
calibration/replacement. The trend table shows the latest 500 observations;
analysis/export retain the full selected history.

## Verified external semantics

Microsoft's [Win32_Battery reference](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-battery)
documents design/full capacity in mWh and zero as an unsupported value for those
properties. It distinguishes `BatteryStatus` (charge/activity) from `Status`
(device condition). Code 2 does not establish that charging is occurring.
The fallback and display now preserve those distinctions. Documented device
conditions `Pred Fail` and `NonRecover` are handled as explicit fault states;
unknown strings and negated phrases do not automatically become faults.

Lenovo's [BIOS WMI guide](https://docs.lenovocdrt.com/ref/bios/wmi/wmi_guide/)
documents setting/save as separate calls, case-sensitive setting names,
model-dependent availability, and specific firmware return values. The GUI keeps
live setting-name discovery, checks both stages before saving, and does not
infer threshold support or enforcement from cached registry flags.

That guide also documents a newer `Lenovo_WmiOpcodeInterface` password flow.
**The current firmware writer retains the supplied script's legacy password
flow; modern opcode authentication is not implemented or hardware-validated.**
An authentication failure is reported rather than treated as an unsupported
battery. No firmware calls were made during this review.

## Deliberate differences retained

- Idle Lenovo `NoActivity` is not a battery failure. The supplied classification
  function's unknown-status catch-all caused the screenshot's false Critical.
- Capacity health is a derived ratio, separate from reported condition/health,
  current charge, and source-specific activity.
- The script's manufacturer whitelist does not establish authenticity, legal
  compliance, or a fleet procurement rule. The GUI displays reported identity
  without importing those conclusions.
- Broad model-name soldered-RAM claims are not carried over: the exact model and
  generation require a hardware manual. BIOS release age is not device age.
- Thermal and age/scoring thresholds remain clearly attributed to the original
  policy; they are not presented as verified universal OEM limits or measured
  battery age/reliability.
- Historical Windows battery-report rows are not assigned to the currently
  installed pack without identity evidence. Other PSUM/LenovoUtility data files
  are not migrated or changed automatically.
- Registry profile presence is cached evidence of unknown age, not proof that
  Vantage currently offers or enforces thresholds. Permission failures remain
  distinct from missing keys and unsupported hardware.

## Validation

Focused tests cover field preservation, unsupported Windows capacities,
charge/device-status separation, freshness boundaries, cached threshold flags,
trend regression, pack isolation, early/flat/upward histories, and no-op firmware
sequencing. See `VALIDATION.md` for the final run counts and live-check limits.
