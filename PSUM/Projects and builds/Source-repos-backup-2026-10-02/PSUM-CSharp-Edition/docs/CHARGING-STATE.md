# Idle, charging pauses and temperature

PSUM preserves live Windows charging/discharging flags separately from cached
Lenovo status and condition text. Missing flags no longer default to Idle.
Live charging or discharging takes precedence over cached pause reports.

When live flags explicitly indicate idle and AC is connected, PSUM explains that
charge thresholds, conservation settings or firmware policy may be responsible.
System-wide AC is used only for a single battery; multi-pack results require
per-pack `BatteryStatus.PowerOnline` evidence.

45°C is PSUM's advisory threshold for elevated temperature, not a Lenovo firmware
cutoff or a safety diagnosis. At or above it, a live temperature reading produces
an advisory. For idle-on-AC readings the message is “Battery temperature elevated
— charging may be temporarily suspended.” It explicitly says temperature alone
does not confirm thermal protection. A cached Lenovo temperature is instead
labelled cached, with current temperature unavailable.

An explicit pause reason is used only when Lenovo and Windows serials uniquely
match, live readings are idle on AC, and the cache has not been rejected as stale.
The display always qualifies it as a **Lenovo cached report**; serial matching
does not establish freshness. Missing serials, ambiguous packs and replaced
batteries cannot provide a classified pause reason.

The current conservative text allowlist recognizes only these exact English
reports (ignoring case and surrounding whitespace):

- `Charging paused / thermal protection`, `Charging suspended due to temperature`
- `Charging paused / charge threshold`, `Charging stopped at charge threshold`
- `Charging paused / conservation mode`
- `Charging paused / firmware policy`

These are explicit text interpretations, not documented Lenovo enum mappings.
Unknown, numeric, localized, generic overheated or negated text is not classified.
Raw Lenovo Status and Condition remain visible in separately labelled cached rows.
No raw provider text is added to history.

## Evidence and validation

Read-only inspection of this machine's `ROOT\Lenovo:Lenovo_Battery` schema found
string fields Status, Condition and Temperature, but no dedicated thermal-protection
flag or enum mapping. Its observed values were NoActivity, Normal and 30°C.
Those values do not establish a thermal pause. Explicit pause scenarios are
fixture-tested, not claimed as observed on this machine.

Lenovo documents that temperature extremes can delay charging in
[charging-status troubleshooting](https://pcsupport.lenovo.com/na/nb/solutions/ht100405/),
and conservation settings can stop charging while plugged in in
[its conservation-mode article](https://support.lenovo.com/au/en/solutions/ht103159-battery-charge-stops-at-60-plugged-in-not-charging-windows-ideapad).
Neither reference establishes a universal firmware cutoff or a Lenovo WMI enum.
