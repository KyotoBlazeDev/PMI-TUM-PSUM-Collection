"""Load resistance (derived) vs internal resistance (estimated).

R_load = V^2 / P is the effective external load. It is not Ri.
"""

from __future__ import annotations

from dataclasses import dataclass


MIN_ABS_WATTS = 2.0
MIN_LOAD_WATTS = 0.5


@dataclass(frozen=True)
class ResistanceEstimate:
    milliohms: float | None
    estimated: bool
    reason: str


@dataclass(frozen=True)
class LoadResistance:
    ohms: float | None
    current_a: float | None
    origin: str
    reason: str


def calculate_load_resistance(
    voltage_v: float | None,
    power_w: float | None,
) -> LoadResistance:
    """Effective load: R = V^2 / P and I = P / V. Not internal resistance."""
    if voltage_v is None or voltage_v <= 0:
        return LoadResistance(None, None, "unavailable", "voltage unavailable")
    if power_w is None:
        return LoadResistance(None, None, "unavailable", "power unavailable")
    if abs(power_w) < MIN_LOAD_WATTS:
        return LoadResistance(
            None,
            None,
            "unavailable",
            "power near zero; load resistance not defined at rest",
        )
    current_a = abs(power_w) / voltage_v
    ohms = (voltage_v * voltage_v) / abs(power_w)
    return LoadResistance(
        ohms,
        current_a,
        "derived",
        "R = V^2 / P (effective load, not battery Ri)",
    )


def estimate_resistance_mohm(
    voltage_v: float | None,
    power_w: float | None,
    rest_voltage_v: float | None = None,
) -> ResistanceEstimate:
    """
    R ≈ (V_rest - V_load) / I, I = P / V.

    Without a measured rest voltage this cannot be computed honestly.
    A single (V, P) sample is not enough.
    """
    if voltage_v is None or voltage_v <= 0:
        return ResistanceEstimate(None, False, "voltage unavailable")
    if power_w is None or abs(power_w) < MIN_ABS_WATTS:
        return ResistanceEstimate(None, False, "current/power too small or unavailable")
    if rest_voltage_v is None:
        return ResistanceEstimate(
            None,
            False,
            "unavailable (need load ΔV/ΔI)",
        )
    current_a = abs(power_w) / voltage_v
    if current_a < 0.05:
        return ResistanceEstimate(None, False, "current too small")
    drop = rest_voltage_v - voltage_v
    if drop <= 0:
        return ResistanceEstimate(None, False, "no voltage drop versus rest sample")
    mohm = (drop / current_a) * 1000.0
    return ResistanceEstimate(mohm, True, "Vdrop/I from rest vs load samples")
