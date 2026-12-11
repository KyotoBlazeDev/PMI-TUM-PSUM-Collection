"""Native Windows aggregate power status used as an independent fallback."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass


UNKNOWN_BYTE = 255
UNKNOWN_LIFETIME = 0xFFFFFFFF


@dataclass(frozen=True)
class SystemPowerStatus:
    ac_online: bool | None
    charging: bool | None
    remaining_pct: int | None
    battery_saver: bool | None
    remaining_seconds: int | None


class _NativeStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_uint32),
        ("BatteryFullLifeTime", ctypes.c_uint32),
    ]


def normalize_system_power_status(
    ac_line: int,
    battery_flag: int,
    percent: int,
    saver: int,
    lifetime: int,
) -> SystemPowerStatus:
    return SystemPowerStatus(
        ac_online=None if ac_line == UNKNOWN_BYTE else ac_line == 1,
        charging=None if battery_flag == UNKNOWN_BYTE else bool(battery_flag & 8),
        remaining_pct=None if percent == UNKNOWN_BYTE else max(0, min(100, percent)),
        battery_saver=None if saver == UNKNOWN_BYTE else saver == 1,
        remaining_seconds=None if lifetime == UNKNOWN_LIFETIME else lifetime,
    )


def collect_system_power_status() -> SystemPowerStatus | None:
    try:
        native = _NativeStatus()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(native)):
            return None
    except (AttributeError, OSError):
        return None
    return normalize_system_power_status(
        native.ACLineStatus,
        native.BatteryFlag,
        native.BatteryLifePercent,
        native.SystemStatusFlag,
        native.BatteryLifeTime,
    )


def apply_system_power_fallback(battery, status: SystemPowerStatus | None):
    """Fill missing aggregate fields without overwriting per-pack WMI telemetry."""
    if status is None:
        return battery
    battery.battery_saver = status.battery_saver
    battery.power_online = status.ac_online
    if status.charging is True:
        battery.charging = True
        battery.discharging = False
    elif status.ac_online is False:
        battery.charging = False
        battery.discharging = True
    elif status.ac_online is True and status.charging is False:
        battery.charging = False
        battery.discharging = False
    if battery.remaining_percentage is None and status.remaining_pct is not None:
        battery.remaining_percentage = status.remaining_pct
        battery.provenance["remaining_percentage"] = "GetSystemPowerStatus.BatteryLifePercent"
    if not battery.status or battery.status.lower() == "unknown":
        if status.charging:
            battery.status = "Charging"
            battery.provenance["status"] = "GetSystemPowerStatus.BatteryFlag"
        elif status.ac_online is False:
            battery.status = "Discharging"
            battery.provenance["status"] = "GetSystemPowerStatus.ACLineStatus"
    if not battery.adapter and status.ac_online is True:
        battery.adapter = "AC power"
        battery.provenance["adapter"] = "GetSystemPowerStatus.ACLineStatus"
    if not battery.remaining_time and status.remaining_seconds is not None:
        hours, remainder = divmod(status.remaining_seconds, 3600)
        minutes = remainder // 60
        battery.remaining_time = f"{hours}h {minutes:02d}m"
        battery.provenance["remaining_time"] = "GetSystemPowerStatus.BatteryLifeTime"
    return battery
