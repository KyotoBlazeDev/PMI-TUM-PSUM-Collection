"""PSUM capacity health — FCC / design only. Independent of Lenovo BatteryHealth."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from psum.config import SETTINGS, HealthThresholds


def calculate_health(
    full_charge_capacity_wh: float | None,
    design_capacity_wh: float | None,
) -> float | None:
    if full_charge_capacity_wh is None or design_capacity_wh is None:
        return None
    if (not isfinite(full_charge_capacity_wh) or not isfinite(design_capacity_wh)
            or full_charge_capacity_wh <= 0 or design_capacity_wh <= 0):
        return None
    return (full_charge_capacity_wh / design_capacity_wh) * 100


def calculate_capacity_wear(
    full_charge_capacity_wh: float | None,
    design_capacity_wh: float | None,
) -> float | None:
    health = calculate_health(full_charge_capacity_wh, design_capacity_wh)
    if health is None:
        return None
    return max(0.0, 100.0 - health)


def classify_health(
    health_percent: float | None,
    thresholds: HealthThresholds | None = None,
) -> str | None:
    if health_percent is None or not isfinite(health_percent):
        return None
    limits = thresholds or SETTINGS.health
    if health_percent >= limits.good:
        return "GOOD"
    if health_percent >= limits.degraded:
        return "DEGRADED"
    return "WORN"


def implied_charge_percent(
    remaining_capacity_wh: float | None,
    full_charge_capacity_wh: float | None,
) -> float | None:
    """Derived from energy fields only. Not a replacement for the WMI gauge."""
    if remaining_capacity_wh is None or full_charge_capacity_wh is None:
        return None
    if (not isfinite(remaining_capacity_wh) or not isfinite(full_charge_capacity_wh)
            or full_charge_capacity_wh <= 0):
        return None
    return (remaining_capacity_wh / full_charge_capacity_wh) * 100


def cycle_life_used(
    cycle_count: int | None,
    reference_cycles: int | None = None,
) -> float | None:
    reference = reference_cycles or SETTINGS.cycle_life.reference_cycles
    if cycle_count is None or reference <= 0:
        return None
    return min((cycle_count / reference) * 100.0, 100.0)


@dataclass(frozen=True)
class HealthReport:
    capacity_health_pct: float | None
    capacity_wear_pct: float | None
    capacity_class: str | None
    implied_charge_pct: float | None
    reported_charge_pct: int | None
    percent_inconsistent: bool
    cycle_count: int | None
    cycle_life_used_pct: float | None
    cycle_life_reference: int
    lenovo_health: str | None
    uncertainty_reason: str | None = None


def analyze_health(battery) -> HealthReport:
    health = calculate_health(
        battery.full_charge_capacity_wh,
        battery.design_capacity_wh,
    )
    wear = calculate_capacity_wear(
        battery.full_charge_capacity_wh,
        battery.design_capacity_wh,
    )
    implied = implied_charge_percent(
        battery.remaining_capacity_wh,
        battery.full_charge_capacity_wh,
    )
    reported = battery.remaining_percentage
    inconsistent = implied is not None and (implied < 0 or implied > 100)
    if implied is not None and reported is not None:
        inconsistent = inconsistent or abs(implied - reported) >= 15

    reason = None
    if inconsistent:
        reason = (
            "Battery readings disagree; capacity health is uncertain. "
            "Remaining energy, full-charge capacity or gauge may be stale or inconsistent. "
            "After replacement, Lenovo's snapshot may describe the previous battery; "
            "PSUM query time does not confirm snapshot freshness."
        )
        health = wear = None

    lenovo = battery.lenovo_health
    if lenovo is None and battery.battery_health in {"Green", "Yellow", "Red", "Unknown"}:
        lenovo = battery.battery_health

    return HealthReport(
        capacity_health_pct=health,
        capacity_wear_pct=wear,
        capacity_class="UNCERTAIN" if reason else classify_health(health),
        implied_charge_pct=None if inconsistent else implied,
        reported_charge_pct=reported,
        percent_inconsistent=inconsistent,
        cycle_count=battery.cycle_count,
        cycle_life_used_pct=cycle_life_used(battery.cycle_count),
        cycle_life_reference=SETTINGS.cycle_life.reference_cycles,
        lenovo_health=lenovo,
        uncertainty_reason=reason,
    )
