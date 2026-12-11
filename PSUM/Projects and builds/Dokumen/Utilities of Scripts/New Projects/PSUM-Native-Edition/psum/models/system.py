from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SystemInfo:
    manufacturer: str | None = None
    model: str | None = None
    name: str | None = None
    bios_version: str | None = None
    bios_release: str | None = None
    serial_number: str | None = None
    source: str = "Windows WMI"
    platform_role: str = "Unknown"
