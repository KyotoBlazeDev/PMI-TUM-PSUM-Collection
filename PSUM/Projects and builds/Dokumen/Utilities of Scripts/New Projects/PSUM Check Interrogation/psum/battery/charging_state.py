"""Normalize low-level power values into a small display state."""

from __future__ import annotations

from enum import Enum

from .telemetry import BatteryTelemetry


class ChargingState(str, Enum):
    CHARGING = "Charging"
    FULL = "Full"
    IDLE = "Idle"
    CHARGING_PAUSED = "Charging paused"
    DISCHARGING = "Discharging"
    NO_BATTERY = "No battery"
    UNKNOWN = "Unknown"


def charging_state(telemetry: BatteryTelemetry) -> ChargingState:
    if telemetry.charge_percent is None:
        return ChargingState.NO_BATTERY
    if telemetry.charging:
        return ChargingState.CHARGING
    if telemetry.ac_connected and telemetry.charge_percent >= 100:
        return ChargingState.FULL
    if telemetry.ac_connected and telemetry.charging is False and telemetry.confirmed_charging_pause:
        return ChargingState.CHARGING_PAUSED
    if telemetry.ac_connected and telemetry.charging is False:
        return ChargingState.IDLE
    if telemetry.ac_connected is False:
        return ChargingState.DISCHARGING
    return ChargingState.UNKNOWN
