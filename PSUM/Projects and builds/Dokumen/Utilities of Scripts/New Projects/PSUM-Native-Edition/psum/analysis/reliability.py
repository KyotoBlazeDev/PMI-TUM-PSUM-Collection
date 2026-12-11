"""Transparent 0–100 reliability score. Every deduction is listed."""

from __future__ import annotations

from dataclasses import dataclass, field

from psum.analysis.health import HealthReport, analyze_health, cycle_life_used
from psum.config import SETTINGS, ReliabilityWeights
from psum.models.battery import BatteryData


CORE_FIELDS = (
    "design_capacity_wh",
    "full_charge_capacity_wh",
    "remaining_capacity_wh",
    "voltage",
    "temperature_c",
    "cycle_count",
    "remaining_percentage",
)


def estimate_cycle_wear(
    cycle_count: int | None,
    design_cycles: int = 800,
) -> float | None:
    """Backward-compatible alias for cycle-life used (not capacity wear)."""
    return cycle_life_used(cycle_count, design_cycles)


@dataclass
class ReliabilityReport:
    score: int
    classification: str
    deductions: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)


def classify_score(score: int) -> str:
    if score >= 90:
        return "Excellent"
    if score >= 75:
        return "Good"
    if score >= 55:
        return "Fair"
    if score >= 35:
        return "Poor"
    return "Critical"


def score_reliability(
    battery: BatteryData,
    health: HealthReport | None = None,
    weights: ReliabilityWeights | None = None,
) -> ReliabilityReport:
    weights = weights or SETTINGS.reliability
    health = health or analyze_health(battery)
    score = 100
    deductions: list[str] = []
    missing = [name for name in CORE_FIELDS if getattr(battery, name) is None]

    for name in missing:
        score -= weights.missing_field
        deductions.append(f"-{weights.missing_field} missing {name}")

    source = battery.primary_source or battery.source or ""
    if source == "Example":
        score -= weights.example_source_penalty
        deductions.append(f"-{weights.example_source_penalty} example source")
    elif "Lenovo" not in source:
        score -= weights.windows_only_penalty
        deductions.append(f"-{weights.windows_only_penalty} Windows-only source")

    if health.percent_inconsistent:
        score -= weights.inconsistent_percent_penalty
        deductions.append(
            f"-{weights.inconsistent_percent_penalty} reported % vs remaining/FCC disagree"
        )

    if health.capacity_health_pct is not None and health.capacity_health_pct < 80:
        drop = int(round((80 - health.capacity_health_pct) * weights.low_health_scale))
        if drop:
            score -= drop
            deductions.append(f"-{drop} capacity health {health.capacity_health_pct:.1f}%")

    if health.cycle_life_used_pct is not None and health.cycle_life_used_pct > 50:
        drop = int(round((health.cycle_life_used_pct - 50) * weights.high_cycle_life_scale))
        if drop:
            score -= drop
            deductions.append(f"-{drop} cycle-life used {health.cycle_life_used_pct:.1f}%")

    score = max(0, min(100, score))
    return ReliabilityReport(
        score=score,
        classification=classify_score(score),
        deductions=deductions,
        missing_fields=missing,
    )
