"""Per-field data quality contract.

Scalar BatteryData fields stay as they are. This layer describes *how*
each value should be trusted, not a second copy of the measurements.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class Origin(str, Enum):
    MEASURED = "measured"
    ESTIMATED = "estimated"
    DERIVED = "derived"
    UNAVAILABLE = "unavailable"
    EXAMPLE = "example"


class SourceRole(str, Enum):
    PRIMARY = "primary"
    SUPPLEMENT = "supplement"
    FALLBACK = "fallback"
    DERIVED = "derived"
    EXAMPLE = "example"


@dataclass(frozen=True)
class TelemetryField:
    name: str
    value: Any
    unit: str | None
    source: str | None
    source_family: str | None
    role: SourceRole
    origin: Origin
    timestamp: datetime | None
    confidence: float
    reason: str | None = None


@dataclass
class SourcePlan:
    """How collectors contributed to one snapshot."""

    primary: str | None = None
    supplements: list[str] = field(default_factory=list)
    fallback: str | None = None
    data_sources: list[str] = field(default_factory=list)
    fallback_used: bool = False
    supplement_used: bool = False
    primary_failed: bool = False

    def label_data_sources(self) -> str:
        return " + ".join(self.data_sources) if self.data_sources else "none"

    def label_supplement(self) -> str:
        return " + ".join(self.supplements) if self.supplements else "none"

    def label_fallback(self) -> str:
        if not self.fallback_used:
            return "no"
        return self.fallback or "yes"


FIELD_UNITS: dict[str, str | None] = {
    "remaining_percentage": "%",
    "remaining_capacity_wh": "Wh",
    "full_charge_capacity_wh": "Wh",
    "design_capacity_wh": "Wh",
    "voltage": "V",
    "wattage": "W",
    "temperature_c": "°C",
    "cycle_count": "cycles",
    "adapter_wattage_w": "W",
    "capacity_health_pct": "%",
    "capacity_wear_pct": "%",
    "implied_charge_pct": "%",
    "cycle_life_used_pct": "%",
    "lenovo_health": None,
    "status": None,
    "manufacturer": None,
    "device_chemistry": None,
    "fru_part_number": None,
}


def family_from_source(source: str | None) -> str | None:
    if not source:
        return None
    text = source.lower()
    if "example" in text:
        return "Example"
    if "lenovo" in text:
        return "Lenovo WMI"
    if "win32" in text or "batterystatic" in text or "batterystatus" in text:
        return "Windows WMI"
    if text.startswith("windows") or "root\\wmi" in text:
        return "Windows WMI"
    if source.startswith("Battery") or source.startswith("Win32_"):
        return "Windows WMI"
    if "psum" in text or "derived" in text or "estimate" in text:
        return "PSUM"
    return source


def role_for_family(family: str | None, plan: SourcePlan) -> SourceRole:
    if family == "Example":
        return SourceRole.EXAMPLE
    if family == "PSUM":
        return SourceRole.DERIVED
    if plan.fallback_used and family and family == plan.fallback:
        return SourceRole.FALLBACK
    if family == plan.primary:
        return SourceRole.PRIMARY
    if family and family in plan.supplements:
        return SourceRole.SUPPLEMENT
    if family == "Lenovo WMI":
        return SourceRole.PRIMARY
    if family == "Windows WMI" and plan.fallback_used:
        return SourceRole.FALLBACK
    if family == "Windows WMI":
        return SourceRole.SUPPLEMENT
    return SourceRole.PRIMARY


def confidence_for(origin: Origin, role: SourceRole, degraded: bool = False) -> float:
    table = {
        (Origin.MEASURED, SourceRole.PRIMARY): 0.92,
        (Origin.MEASURED, SourceRole.SUPPLEMENT): 0.75,
        (Origin.MEASURED, SourceRole.FALLBACK): 0.65,
        (Origin.DERIVED, SourceRole.DERIVED): 1.0,
        (Origin.ESTIMATED, SourceRole.DERIVED): 0.40,
        (Origin.EXAMPLE, SourceRole.EXAMPLE): 0.20,
        (Origin.UNAVAILABLE, SourceRole.PRIMARY): 0.0,
    }
    score = table.get((origin, role), 0.50)
    if degraded:
        score = min(score, 0.40)
    return score
