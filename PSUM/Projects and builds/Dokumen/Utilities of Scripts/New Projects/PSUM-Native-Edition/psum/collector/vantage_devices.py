"""Documented Windows power and monitor interfaces, with capability discovery."""
import ctypes
import locale
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

from .vantage_backend import powershell_json


GUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")


class SystemPowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_uint32), ("BatteryFullLifeTime", ctypes.c_uint32)]


def decode_power(status):
    flags = status.BatteryFlag
    return {"ac_connected": {0: False, 1: True}.get(status.ACLineStatus),
            "battery_present": None if flags == 255 else not bool(flags & 128),
            "charging": None if flags == 255 or flags & 128 else bool(flags & 8),
            "charge_percent": status.BatteryLifePercent if status.BatteryLifePercent <= 100 and not flags & 128 else None,
            "battery_saver": bool(status.SystemStatusFlag),
            "remaining_seconds": None if status.BatteryLifeTime == 0xFFFFFFFF else status.BatteryLifeTime}


def battery_status():
    if sys.platform != "win32":
        raise RuntimeError("Power status requires Windows.")
    status = SystemPowerStatus()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    function = kernel.GetSystemPowerStatus
    function.argtypes = [ctypes.POINTER(SystemPowerStatus)]
    function.restype = ctypes.c_int
    if not function(ctypes.byref(status)):
        raise ctypes.WinError(ctypes.get_last_error())
    return decode_power(status)


def powercfg(*arguments):
    if sys.platform != "win32":
        raise RuntimeError("Power plans require Windows.")
    executable = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/powercfg.exe"
    result = subprocess.run([str(executable), *arguments], capture_output=True,
                            encoding=locale.getpreferredencoding(False), errors="replace", timeout=20,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "Power plan operation failed.")
    return result.stdout


def parse_plans(output):
    plans = []
    for line in output.splitlines():
        match = GUID.search(line)
        if match:
            suffix = line[match.end():].strip()
            name = suffix.rstrip("* ").strip()
            if name.startswith("(") and name.endswith(")"):
                name = name[1:-1]
            plans.append({"guid": match.group().lower(), "name": name, "active": suffix.endswith("*")})
    return plans


def power_plans():
    return parse_plans(powercfg("/list"))


def set_power_plan(guid):
    guid = str(uuid.UUID(guid))
    if guid not in {plan["guid"] for plan in power_plans()}:
        raise ValueError("The selected power plan no longer exists. Refresh and choose again.")
    powercfg("/setactive", guid)
    plans = power_plans()
    if not any(plan["guid"] == guid and plan["active"] for plan in plans):
        raise RuntimeError("Windows did not report the selected plan as active.")
    return plans


def monitors():
    return powershell_json("Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Where-Object Active | Select-Object InstanceName,CurrentBrightness,Level")


def set_brightness(instance, level):
    if type(level) is not int or not 0 <= level <= 100:
        raise ValueError("Brightness must be an integer from 0 to 100.")
    known = next((monitor for monitor in monitors() if monitor["InstanceName"] == instance), None)
    if known is None:
        raise ValueError("The selected monitor is unavailable. Refresh and choose again.")
    if known.get("Level") and level not in known["Level"]:
        raise ValueError("Choose a brightness level supported by this monitor.")
    literal = "'" + instance.replace("'", "''") + "'"
    result = powershell_json(
        "$monitor = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods "
        f"| Where-Object {{ $_.Active -and $_.InstanceName -eq {literal} }}; "
        "if (-not $monitor) { throw 'Monitor brightness control is unavailable.' }; "
        "$monitor | Invoke-CimMethod -MethodName WmiSetBrightness "
        f"-Arguments @{{ Timeout=[uint32]0; Brightness=[byte]{level} }} | Select-Object ReturnValue"
    )
    if not result or any(row.get("ReturnValue") != 0 for row in result):
        raise RuntimeError("The monitor rejected the brightness change.")
    refreshed = monitors()
    current = next((m for m in refreshed if m["InstanceName"] == instance), None)
    if current is None or current["CurrentBrightness"] != level:
        raise RuntimeError("The requested brightness was not confirmed by the monitor.")
    return refreshed


def capabilities():
    result = {}
    for name, operation in (("power_status", battery_status), ("power_plans", power_plans), ("brightness", monitors)):
        try:
            result[name] = {"available": True, "data": operation()}
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            result[name] = {"available": False, "error": str(exc)}
    return result

