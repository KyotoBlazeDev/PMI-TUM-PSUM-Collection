"""Stateful live-analysis helpers; no battery settings are modified."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from statistics import median
from time import monotonic


@dataclass
class RuntimeSmoother:
    samples: deque[float] = field(default_factory=lambda: deque(maxlen=9))
    state: str | None = None

    def update(self, state: str, remaining_wh: float | None, power_w: float | None) -> str | None:
        if state != self.state:
            self.samples.clear()
            self.state = state
        if (
            state != "Discharging"
            or remaining_wh is None
            or remaining_wh < 0
            or power_w is None
            or power_w >= -0.5
        ):
            return None
        self.samples.append(abs(power_w))
        hours = remaining_wh / median(self.samples)
        return f"{int(hours)}h {int((hours % 1) * 60):02d}m"


@dataclass
class VoltageSagTracker:
    previous_v: float | None = None
    previous_current_a: float | None = None
    previous_at: float | None = None
    pack_key: object | None = None

    def update(
        self, voltage_v: float | None, power_w: float | None,
        *, state: str = "Discharging", pack_key: object = None,
        now: float | None = None,
    ) -> float | None:
        if pack_key != self.pack_key or state != "Discharging":
            self.previous_v = self.previous_current_a = self.previous_at = None
            self.pack_key = pack_key
        if state != "Discharging" or voltage_v is None or voltage_v <= 0 or power_w is None or power_w >= 0:
            self.previous_v = self.previous_current_a = self.previous_at = None
            return None
        now = monotonic() if now is None else now
        current = abs(power_w) / voltage_v
        prior_v, prior_i, prior_at = self.previous_v, self.previous_current_a, self.previous_at
        self.previous_v, self.previous_current_a, self.previous_at = voltage_v, current, now
        if prior_v is None or prior_i is None or prior_at is None or not 0 <= now - prior_at <= 30:
            return None
        delta_i = current - prior_i
        delta_v = prior_v - voltage_v
        if delta_i < 0.5 or delta_v <= 0:
            return None
        return (delta_v / delta_i) * 1000.0


@dataclass
class AlertTracker:
    active: str | None = None

    def update(self, percent: int | None, low: int, critical: int, hysteresis: int = 2) -> str | None:
        previous = self.active
        if percent is None:
            return None
        if percent <= critical:
            self.active = "critical"
        elif percent <= low:
            self.active = "low"
        elif percent > low + hysteresis:
            self.active = None
        return self.active if self.active != previous else None
