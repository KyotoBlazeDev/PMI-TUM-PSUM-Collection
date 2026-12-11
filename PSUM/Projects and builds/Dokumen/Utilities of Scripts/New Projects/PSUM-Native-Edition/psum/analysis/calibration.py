"""Calibration eligibility only. Native Edition never resets the pack."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from psum.analysis.health import implied_charge_percent
from psum.config import SETTINGS, CalibrationPolicy
from psum.models.battery import BatteryData


@dataclass
class CalibrationStatus:
    state: str
    eligible: bool
    reason: str
    last_observation: datetime | None
    next_eligible: datetime | None
    observations_in_window: int
    fcc_variance_pct: float | None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def evaluate_calibration(
    battery: BatteryData,
    history: list[dict],
    last_calibration: datetime | None = None,
    policy: CalibrationPolicy | None = None,
    now: datetime | None = None,
) -> CalibrationStatus:
    policy = policy or SETTINGS.calibration
    now = now or _now()

    if last_calibration is not None:
        next_ok = last_calibration + timedelta(days=policy.minimum_cooldown_days)
        if now < next_ok:
            return CalibrationStatus(
                state="cooldown",
                eligible=False,
                reason=f"Cooldown active until {next_ok.date()}",
                last_observation=history[-1]["timestamp"] if history else None,
                next_eligible=next_ok,
                observations_in_window=len(history),
                fcc_variance_pct=None,
            )

    window_start = now - timedelta(hours=policy.validation_window_hours)
    window = [row for row in history if row["timestamp"] >= window_start]
    fcc_values = [row["fcc_wh"] for row in window if row.get("fcc_wh") is not None]

    variance = None
    if fcc_values:
        mean = sum(fcc_values) / len(fcc_values)
        if mean:
            spread = max(fcc_values) - min(fcc_values)
            variance = (spread / mean) * 100.0

    last_obs = history[-1]["timestamp"] if history else None
    if last_obs is not None:
        next_obs = last_obs + timedelta(hours=policy.observation_interval_hours)
    else:
        next_obs = now

    reported = battery.remaining_percentage
    at_full = (
        reported is not None and reported >= policy.full_charge_threshold_pct
    )

    if len(window) < policy.required_observations:
        return CalibrationStatus(
            state="collecting",
            eligible=False,
            reason=(
                f"{len(window)}/{policy.required_observations} observations "
                f"in the last {policy.validation_window_hours}h"
            ),
            last_observation=last_obs,
            next_eligible=next_obs,
            observations_in_window=len(window),
            fcc_variance_pct=variance,
        )

    # Recommendation only: gauge disagreement or FCC movement.
    implied_needed = False
    implied = implied_charge_percent(
        battery.remaining_capacity_wh, battery.full_charge_capacity_wh
    )
    if implied is not None:
        if reported is not None and abs(implied - reported) >= policy.fcc_change_trigger_pct:
            implied_needed = True

    fcc_moved = variance is not None and variance >= policy.fcc_change_trigger_pct
    stable = variance is not None and variance <= policy.stable_fcc_variance_pct

    if implied_needed or fcc_moved:
        return CalibrationStatus(
            state="recommended",
            eligible=True,
            reason=(
                "Gauge/capacity disagreement or FCC movement exceeds "
                f"{policy.fcc_change_trigger_pct}%"
            ),
            last_observation=last_obs,
            next_eligible=now,
            observations_in_window=len(window),
            fcc_variance_pct=variance,
        )

    if at_full and stable:
        return CalibrationStatus(
            state="stable",
            eligible=False,
            reason="FCC stable inside the validation window",
            last_observation=last_obs,
            next_eligible=next_obs,
            observations_in_window=len(window),
            fcc_variance_pct=variance,
        )

    return CalibrationStatus(
        state="watch",
        eligible=False,
        reason="Not enough evidence to recommend calibration",
        last_observation=last_obs,
        next_eligible=next_obs,
        observations_in_window=len(window),
        fcc_variance_pct=variance,
    )
