"""Trend math over stored observations. A single sample is not a trend."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Observation:
    timestamp: datetime
    fcc_wh: float | None
    design_wh: float | None
    health_pct: float | None
    cycle_count: int | None
    voltage: float | None
    temperature_c: float | None
    power_w: float | None
    remaining_wh: float | None


@dataclass
class TrendReport:
    samples: int
    fcc_change_wh: float | None
    fcc_change_pct: float | None
    health_change_pct: float | None
    cycle_change: int | None
    first_timestamp: datetime | None
    last_timestamp: datetime | None
    note: str


def analyze_trends(rows: list[Observation]) -> TrendReport:
    if len(rows) < 2:
        ts = rows[0].timestamp if rows else None
        return TrendReport(
            samples=len(rows),
            fcc_change_wh=None,
            fcc_change_pct=None,
            health_change_pct=None,
            cycle_change=None,
            first_timestamp=ts,
            last_timestamp=ts,
            note="Need at least two observations to compute a trend",
        )

    first, last = rows[0], rows[-1]
    fcc_change = None
    fcc_pct = None
    if first.fcc_wh is not None and last.fcc_wh is not None:
        fcc_change = last.fcc_wh - first.fcc_wh
        if first.fcc_wh:
            fcc_pct = (fcc_change / first.fcc_wh) * 100.0

    health_change = None
    if first.health_pct is not None and last.health_pct is not None:
        health_change = last.health_pct - first.health_pct

    cycle_change = None
    if first.cycle_count is not None and last.cycle_count is not None:
        cycle_change = last.cycle_count - first.cycle_count

    return TrendReport(
        samples=len(rows),
        fcc_change_wh=fcc_change,
        fcc_change_pct=fcc_pct,
        health_change_pct=health_change,
        cycle_change=cycle_change,
        first_timestamp=first.timestamp,
        last_timestamp=last.timestamp,
        note="OK",
    )
