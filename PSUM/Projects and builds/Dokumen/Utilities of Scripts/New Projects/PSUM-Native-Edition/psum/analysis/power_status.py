"""Compact power-meter view. Uses existing telemetry only."""

from __future__ import annotations

from dataclasses import dataclass
import math

from psum.config import SETTINGS
from psum.models.battery import BatteryData


@dataclass(frozen=True)
class PowerStatus:
    source: str
    state: str
    remaining_pct: int | None
    power_w: float | None
    estimated_time: str
    estimated_time_origin: str
    warnings: tuple[str, ...] = ()


_PAUSE_REASONS = {
    "charging paused / thermal protection": "thermal protection",
    "charging suspended due to temperature": "thermal protection",
    "charging paused / charge threshold": "charge threshold",
    "charging stopped at charge threshold": "charge threshold",
    "charging paused / conservation mode": "conservation mode",
    "charging paused / firmware policy": "firmware policy",
}


def _lenovo_pause_reason(battery: BatteryData) -> str | None:
    """Accept only documented, exact cached Lenovo reason strings."""
    if not battery.lenovo_identity_verified or battery.stale_lenovo_snapshot:
        return None
    for value in (battery.lenovo_status, battery.lenovo_condition):
        normalized = (value or "").strip().casefold()
        if normalized in _PAUSE_REASONS:
            return _PAUSE_REASONS[normalized]
    return None


def _confirmed_ac_power(battery: BatteryData) -> bool:
    if battery.power_online is not None:
        return battery.power_online
    adapter = (battery.adapter or "").casefold()
    # Collectors use this exact label only after a live OS power-online signal.
    # Lenovo's adapter field can merely describe compatible hardware.
    if adapter == "ac power":
        return True
    raw_status = battery.raw_windows.get("BatteryStatus", {})
    if isinstance(raw_status, dict):
        value = raw_status.get("PowerOnline")
        return value is True or str(value).casefold() == "true" or value == 1
    return False


def classify_source(battery: BatteryData) -> str:
    if battery.power_online is True:
        return "AC power"
    if battery.power_online is False:
        return "Battery"
    status = (battery.status or "").lower()
    adapter = (battery.adapter or "").lower()
    if "charg" in status or "ac" in adapter or "adapter" in adapter:
        if "discharg" in status:
            return "Battery"
        return "AC power"
    if "discharg" in status:
        return "Battery"
    if battery.wattage is not None and battery.wattage > 1:
        return "AC power"
    if battery.wattage is not None and battery.wattage < -1:
        return "Battery"
    if adapter:
        return "AC power"
    return "Unknown"


def classify_state(battery: BatteryData) -> str:
    status = (battery.status or "").lower()
    watts = battery.wattage
    flags_known = battery.charging is not None and battery.discharging is not None
    if flags_known:
        if battery.charging and battery.discharging:
            return "Charging state inconsistent"
        if battery.charging:
            return "Charging"
        if battery.discharging:
            return "Discharging"
        reason = _lenovo_pause_reason(battery) if _confirmed_ac_power(battery) else None
        if reason:
            return f"Charging paused / {reason} (Lenovo cached report)"
        return "Idle"

    # Current remains useful evidence when explicit ACPI flags are unavailable.
    if watts is not None and watts < -0.5:
        return "Discharging"
    if "discharg" in status:
        return "Discharging"
    if status == "charging":
        return "Charging"
    if watts is not None and watts > 1:
        return "Charging"
    if "full" in status or battery.remaining_percentage == 100:
        return "Full"
    if status in {"ok", "noactivity", "no activity", "idle", "not charging"}:
        return "Charging state unavailable"
    if not status:
        return "Unknown"
    return battery.status or "Unknown"


def estimated_time_label(battery: BatteryData) -> tuple[str, str]:
    if battery.charge_completion_time and classify_state(battery) == "Charging":
        return str(battery.charge_completion_time), "measured"
    if battery.remaining_time:
        return str(battery.remaining_time), "measured"
    watts = battery.wattage
    remain = battery.remaining_capacity_wh
    if (
        classify_state(battery) == "Discharging"
        and watts is not None
        and watts < -0.5
        and remain is not None
        and remain > 0
    ):
        hours = remain / abs(watts)
        whole = int(hours)
        minutes = int((hours - whole) * 60)
        return f"{whole}h {minutes:02d}m", "derived"
    return "N/A", "unavailable"


def summarize_power(battery: BatteryData) -> PowerStatus:
    time_label, origin = estimated_time_label(battery)
    state = classify_state(battery)
    warnings: list[str] = []
    temperature = battery.temperature_c
    threshold = SETTINGS.alerts.elevated_battery_temperature_c
    idle_on_ac = (
        battery.charging is False
        and battery.discharging is False
        and _confirmed_ac_power(battery)
    )
    reason = _lenovo_pause_reason(battery) if idle_on_ac else None
    if idle_on_ac:
        if reason:
            warnings.append(
                f"Lenovo cached report indicates {reason}; current applicability is not confirmed."
            )
        else:
            warnings.append(
                "AC connected; battery is not charging. Charge thresholds, conservation "
                "settings, or firmware policy may be responsible."
            )
    if temperature is not None and math.isfinite(temperature) and temperature >= threshold:
        if battery.temperature_from_windows and idle_on_ac:
            warnings.append(
                f"Battery temperature elevated (PSUM advisory threshold: {threshold:g} °C) — "
                "charging may be temporarily suspended. Temperature alone does not confirm "
                "thermal protection."
            )
        elif battery.temperature_from_windows:
            warnings.append(
                f"Battery temperature elevated (PSUM advisory threshold: {threshold:g} °C; "
                "not a Lenovo firmware cutoff). Temperature alone does not confirm thermal protection."
            )
        else:
            warnings.append(
                f"Cached Lenovo battery temperature elevated (PSUM advisory threshold: "
                f"{threshold:g} °C); current temperature is unavailable."
            )
    return PowerStatus(
        source=classify_source(battery),
        state=state,
        remaining_pct=battery.remaining_percentage,
        power_w=battery.wattage,
        estimated_time=time_label,
        estimated_time_origin=origin,
        warnings=tuple(warnings),
    )
