"""Normalized battery contract between collectors and analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from psum.models.quality import SourcePlan, TelemetryField


@dataclass
class BatteryData:
    adapter: str | None
    battery_id: int | None
    manufacturer: str | None
    fru_part_number: str | None

    design_capacity_wh: float | None
    full_charge_capacity_wh: float | None
    remaining_capacity_wh: float | None

    remaining_percentage: int | None
    cycle_count: int | None

    voltage: float | None
    wattage: float | None
    temperature_c: float | None

    status: str | None
    condition: str | None
    battery_health: str | None

    firmware_version: str | None
    device_chemistry: str | None

    source: str = "Lenovo WMI"

    # Extended identity / adapter (optional so older constructors still work)
    serial_number: str | None = None
    barcode: str | None = None
    manufacture_date: str | None = None
    first_use_date: str | None = None
    design_voltage_v: float | None = None
    charge_completion_time: str | None = None
    remaining_time: str | None = None
    adapter_wattage_w: float | None = None

    # Lenovo qualitative state only (Green / Yellow / Red / Unknown)
    lenovo_health: str | None = None

    # Collection metadata
    primary_source: str | None = None
    fallback_used: bool = False
    supplement_used: bool = False
    collected_at: datetime | None = None
    provenance: dict[str, str] = field(default_factory=dict)
    raw_lenovo: dict[str, Any] = field(default_factory=dict)
    raw_windows: dict[str, Any] = field(default_factory=dict)
    source_plan: SourcePlan | None = None
    quality: dict[str, TelemetryField] = field(default_factory=dict)
    relative_units: bool = False
    field_updated_at: dict[str, datetime] = field(default_factory=dict)
    battery_saver: bool | None = None
    windows_battery_id: int | None = None
    default_alert1_wh: float | None = None
    default_alert2_wh: float | None = None

    # Charging-state evidence.  Keep the individual Windows/ACPI flags instead
    # of inferring them from display text such as Win32_Battery.Status == "OK".
    charging: bool | None = None
    discharging: bool | None = None
    power_online: bool | None = None
    temperature_from_windows: bool = False

    # Lenovo values can be cached.  They may explain an observed idle state,
    # but only after the pack identity has been verified against live Windows
    # telemetry and the snapshot is not known to be stale.
    lenovo_status: str | None = None
    lenovo_condition: str | None = None
    lenovo_identity_verified: bool = False
    stale_lenovo_snapshot: bool = False

    def stamp(self) -> None:
        if self.collected_at is None:
            self.collected_at = datetime.now(timezone.utc)
        if self.primary_source is None:
            self.primary_source = self.source
        if self.lenovo_health is None and self.battery_health in {
            "Green",
            "Yellow",
            "Red",
            "Unknown",
        }:
            self.lenovo_health = self.battery_health
        for name in self.provenance:
            self.field_updated_at.setdefault(name, self.collected_at)


def example_battery() -> BatteryData:
    """Offline sample used when WMI is unavailable. Never mixed into live fields."""
    data = BatteryData(
        adapter="Example Adapter",
        battery_id=0,
        manufacturer="Example",
        fru_part_number=None,
        design_capacity_wh=51.00,
        full_charge_capacity_wh=51.00,
        remaining_capacity_wh=46.07,
        remaining_percentage=90,
        cycle_count=305,
        voltage=16.39,
        wattage=None,
        temperature_c=27.0,
        status="Discharging",
        condition=None,
        battery_health=None,
        firmware_version=None,
        device_chemistry="Li-Ion",
        source="Example",
        primary_source="Example",
        fallback_used=False,
        supplement_used=False,
        provenance={
            "remaining_percentage": "example",
            "remaining_capacity_wh": "example",
            "full_charge_capacity_wh": "example",
            "design_capacity_wh": "example",
        },
    )
    data.stamp()
    return data


def unavailable_battery() -> BatteryData:
    """Explicit offline state; never use fictional telemetry as a fallback."""
    data = BatteryData(
        adapter=None, battery_id=None, manufacturer=None, fru_part_number=None,
        design_capacity_wh=None, full_charge_capacity_wh=None,
        remaining_capacity_wh=None, remaining_percentage=None, cycle_count=None,
        voltage=None, wattage=None, temperature_c=None, status="Unknown",
        condition=None, battery_health=None, firmware_version=None,
        device_chemistry=None, source="Unavailable", primary_source="Unavailable",
    )
    data.stamp()
    return data
