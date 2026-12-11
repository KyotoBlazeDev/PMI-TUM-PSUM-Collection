from __future__ import annotations

from psum.collector.wmi_utils import lookup, properties_to_dict
from psum.models.system import SystemInfo


PLATFORM_ROLES = {
    0: "Unspecified", 1: "Desktop", 2: "Mobile", 3: "Workstation",
    4: "Enterprise server", 5: "SOHO server", 6: "Appliance PC",
    7: "Performance server", 8: "Slate",
}


def collect_platform_role() -> str:
    """Read the Windows power platform role independently of WMI availability."""
    import ctypes
    import sys

    if sys.platform != "win32":
        return "Unknown"
    try:
        query = ctypes.WinDLL("powrprof").PowerDeterminePlatformRoleEx
        query.argtypes = [ctypes.c_ulong]
        query.restype = ctypes.c_int
        return PLATFORM_ROLES.get(query(2), "Unknown")
    except (AttributeError, OSError):
        return "Unknown"


def connect_cim():
    import win32com.client

    locator = win32com.client.Dispatch("WbemScripting.SWbemLocator")
    return locator.ConnectServer(".", r"root\cimv2")


def _first(wmi, class_name: str) -> dict:
    try:
        objects = wmi.ExecQuery(f"SELECT * FROM {class_name}")
        for obj in objects:
            return properties_to_dict(obj)
    except Exception:
        return {}
    return {}


def collect_system_info() -> SystemInfo:
    role = collect_platform_role()
    try:
        cim = connect_cim()
    except Exception:
        return SystemInfo(platform_role=role)
    computer = _first(cim, "Win32_ComputerSystem")
    bios = _first(cim, "Win32_BIOS")
    return SystemInfo(
        manufacturer=lookup(computer, "Manufacturer"),
        model=lookup(computer, "Model"),
        name=lookup(computer, "Name"),
        bios_version=lookup(bios, "SMBIOSBIOSVersion", "Version"),
        bios_release=lookup(bios, "ReleaseDate"),
        serial_number=lookup(bios, "SerialNumber"),
        source="Windows WMI",
        platform_role=role,
    )
