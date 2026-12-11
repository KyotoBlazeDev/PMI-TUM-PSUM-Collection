"""Battery icons shipped with PSUM. Used by the Battery #1 button."""

from __future__ import annotations

from pathlib import Path

from psum.analysis.power_status import PowerStatus
from psum.config import SETTINGS
from psum.models.battery import BatteryData

ASSETS = Path(__file__).resolve().parent.parent / "assets"

ICON_CHARGING = "Battery 2 (Charging).png"
ICON_PLUG = "Plug.png"
ICON_FULL = "Battery 2 (Full).png"
ICON_MID = "Battery 2 (50%).png"
ICON_LOW = "Battery 2 (10%).png"
ICON_ERROR = "Battery 2 (Battery error).png"
ICON_NONE = "Battery 2 (No battery).png"
ICON_UNKNOWN = "Battery (Unknown %).png"

# Three-level gauge: low / half / full split at thirds of the reported %.
ICON_LOW_MAX_PCT = 33
ICON_MID_MAX_PCT = 66


def capacity_storage_percent(battery: BatteryData) -> int | None:
    """Return usable full-charge capacity as a percent of original design."""
    from psum.analysis.health import analyze_health

    if analyze_health(battery).uncertainty_reason:
        return None
    full = battery.full_charge_capacity_wh
    design = battery.design_capacity_wh
    if full is None or design is None or design <= 0:
        return None
    return max(0, int(round((full / design) * 100)))


def capacity_storage_warning(battery: BatteryData) -> str | None:
    from psum.analysis.health import analyze_health

    if analyze_health(battery).uncertainty_reason:
        return None
    full = battery.full_charge_capacity_wh
    design = battery.design_capacity_wh
    if full is None or design is None or design <= 0:
        return None
    raw_percent = (full / design) * 100
    # Commercial Vantage's critical point varies by battery/model. Prefer the
    # classification Lenovo exposes through WMI instead of imposing one fixed
    # percentage on every machine. The configured percentage is only a fallback
    # for systems that expose capacities but no usable Lenovo health state.
    lenovo_state = str(battery.lenovo_health or battery.battery_health or "").strip().casefold()
    critical_states = {"red", "poor", "bad", "critical", "replace", "failed", "failure"}
    noncritical_states = {"green", "good", "normal"}
    if lenovo_state in noncritical_states:
        return None
    if lenovo_state not in critical_states and raw_percent > SETTINGS.alerts.health_critical_pct:
        return None
    percent = max(0, int(round(raw_percent)))
    return f"The battery can only store {percent}% of its original design capacity."


def authorized_service_warning(battery: BatteryData) -> str | None:
    capacity_warning = capacity_storage_warning(battery)
    if capacity_warning is None:
        return None
    return (
        f"{capacity_warning}\n\n"
        "Lenovo classifies the built-in battery as a service part. For safe replacement, "
        "PSUM recommends contacting a Lenovo-authorized technician. Do not puncture, bend, "
        "crush, or dispose of the battery with household waste."
    )


def icon_path(name: str) -> Path:
    """Prefer the PNG Tk PhotoImage can load. Fall back to a sibling file."""
    requested = ASSETS / name
    if requested.exists():
        return requested
    png = requested.with_suffix(".png")
    if png.exists():
        return png
    ico = requested.with_suffix(".ico")
    if ico.exists():
        return ico
    return requested


def choose_battery_icon(battery: BatteryData, meter: PowerStatus) -> Path:
    if battery.remaining_percentage is None and battery.full_charge_capacity_wh is None:
        return icon_path(ICON_NONE)
    pct = meter.remaining_pct
    status = (battery.status or "").lower()
    discharging = (
        meter.state == "Discharging"
        or "discharg" in status
        or (battery.wattage is not None and battery.wattage < -0.5)
    )
    charging = meter.state == "Charging" and not discharging
    idle = status in {"idle", "noactivity", "no activity"}
    if capacity_storage_warning(battery):
        return icon_path(ICON_ERROR)
    # Keep the plug visible for the entire active charging cycle.  A battery
    # can charge at 95% or higher, so switching to the full icon at that point
    # hides the useful charging indication.
    if charging:
        return icon_path(ICON_CHARGING)
    # Windows commonly reports the neutral state as "OK" while the adapter is
    # connected and the battery is not actively charging.  Treat any such
    # non-discharging AC state as plugged in instead of showing a plain gauge.
    if not discharging and (
        meter.source == "AC power" or meter.state == "Full" or idle
    ):
        return icon_path(ICON_PLUG)
    if pct is None:
        return icon_path(ICON_UNKNOWN)
    if discharging and pct <= SETTINGS.alerts.critical_battery_pct:
        return icon_path(ICON_ERROR)
    if pct <= ICON_LOW_MAX_PCT:
        return icon_path(ICON_LOW)
    if pct <= ICON_MID_MAX_PCT:
        return icon_path(ICON_MID)
    return icon_path(ICON_FULL)
