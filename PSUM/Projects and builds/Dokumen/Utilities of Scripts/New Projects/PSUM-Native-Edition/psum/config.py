"""Configurable thresholds and policies. No machine-specific values."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HealthThresholds:
    """Capacity health = FCC / design * 100."""

    good: float = 80.0
    degraded: float = 60.0


@dataclass(frozen=True)
class CycleLifeConfig:
    """Reference cycle life used only for an estimate, not measured wear."""

    reference_cycles: int = 800


@dataclass(frozen=True)
class ReliabilityWeights:
    """Deductions from a starting score of 100. All values are documented."""

    missing_field: int = 4
    windows_only_penalty: int = 8
    example_source_penalty: int = 20
    inconsistent_percent_penalty: int = 10
    low_health_scale: float = 0.4
    high_cycle_life_scale: float = 0.15
    estimated_resistance_note: int = 0


@dataclass(frozen=True)
class CalibrationPolicy:
    minimum_cooldown_days: int = 60
    required_observations: int = 5
    fcc_change_trigger_pct: float = 5.0
    stable_fcc_variance_pct: float = 2.0
    full_charge_threshold_pct: float = 100.0
    observation_interval_hours: int = 6
    validation_window_hours: int = 168
    wmi_freshness_hours: int = 12


@dataclass(frozen=True)
class AlertPolicy:
    """Display-only thresholds. PSUM does not change Windows power policy."""

    low_battery_pct: int = 20
    critical_battery_pct: int = 10
    health_warning_pct: float = 60.0
    health_critical_pct: float = 50.0
    elevated_battery_temperature_c: float = 45.0
    notify: str = "log only"


@dataclass(frozen=True)
class Settings:
    health: HealthThresholds = HealthThresholds()
    cycle_life: CycleLifeConfig = CycleLifeConfig()
    reliability: ReliabilityWeights = ReliabilityWeights()
    calibration: CalibrationPolicy = CalibrationPolicy()
    alerts: AlertPolicy = AlertPolicy()
    history_filename: str = "psum_history.sqlite3"
    lenovo_battery_help_url: str = (
        "https://support.lenovo.com/solutions/ht063051-popular-topics-battery-powerboot"
    )


SETTINGS = Settings()
