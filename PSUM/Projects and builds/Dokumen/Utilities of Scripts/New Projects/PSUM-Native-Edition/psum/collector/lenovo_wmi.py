"""Lenovo ``root\\Lenovo`` collector.

Reads ``Lenovo_Battery`` and ``Lenovo_Odometer``. Every normalized field
records the raw property name that produced it.
"""

from __future__ import annotations

from typing import Any

from psum.collector.wmi_utils import (
    decode_chemistry,
    lookup_with_key,
    parse_int,
    parse_pack_id,
    parse_ssd_activity,
    query_class,
    to_celsius,
    to_capacity_wh,
    to_percentage,
    to_volts,
    to_watts,
    to_wh,
)
from psum.models.battery import BatteryData
from psum.models.odometer import OdometerData
from psum.models.warranty import WarrantyElement


def connect_lenovo_wmi():
    import win32com.client

    locator = win32com.client.Dispatch("WbemScripting.SWbemLocator")
    return locator.ConnectServer(".", r"root\Lenovo")


def class_exists(wmi, class_name: str) -> bool:
    """Return whether a WMI class is registered without raising on older models."""
    try:
        wmi.Get(class_name)
    except Exception:
        return False
    return True


def _assign(
    provenance: dict[str, str],
    field: str,
    class_name: str,
    key: str | None,
) -> None:
    if key:
        provenance[field] = f"{class_name}.{key}"


def battery_from_props(props: dict[str, Any]) -> BatteryData:
    provenance: dict[str, str] = {}
    cls = "Lenovo_Battery"

    def take(field: str, converter, *names: str):
        raw, key = lookup_with_key(props, *names)
        _assign(provenance, field, cls, key)
        return converter(raw) if raw is not None else None

    remaining_pct = take(
        "remaining_percentage",
        to_percentage,
        "RemainingPercentage",
        "EstimatedChargeRemaining",
        "ChargeRemaining",
        "ChargeLevel",
        "Percent",
        "BatteryPercent",
        "CurrentCharge",
    )
    lenovo_health = take(
        "lenovo_health",
        lambda v: str(v).strip() if v is not None else None,
        "BatteryHealth",
        "HealthStatus",
        "Health",
    )

    data = BatteryData(
        adapter=take("adapter", lambda v: str(v) if v is not None else None, "Adapter", "AdapterType", "CompatibleAdapter"),
        battery_id=take("battery_id", parse_pack_id, "BatteryId", "Tag", "BatteryNumber", "InstanceName"),
        manufacturer=take("manufacturer", lambda v: str(v) if v is not None else None, "Manufacturer", "ManufactureName", "Make"),
        fru_part_number=take("fru_part_number", lambda v: str(v) if v is not None else None, "FRUPartNumber", "FruPartNumber", "FRU", "PartNumber"),
        design_capacity_wh=take("design_capacity_wh", to_capacity_wh, "DesignCapacity", "DesignedCapacity"),
        full_charge_capacity_wh=take("full_charge_capacity_wh", to_capacity_wh, "FullChargeCapacity", "FullChargedCapacity", "LastFullCharge"),
        remaining_capacity_wh=take("remaining_capacity_wh", to_wh, "RemainingCapacity", "CurrentCapacity", "ChargeRemainingmWh"),
        remaining_percentage=remaining_pct,
        cycle_count=take("cycle_count", parse_int, "CycleCount", "Cycles", "BatteryCycleCount", "BatteryCycles", "AccumulatedCycles"),
        voltage=take("voltage", to_volts, "Voltage", "PresentVoltage"),
        wattage=take("wattage", to_watts, "Wattage", "Power", "ChargeRate"),
        temperature_c=take("temperature_c", to_celsius, "Temperature", "BatteryTemperature", "TemperatureC"),
        status=take("status", lambda v: str(v) if v is not None else None, "Status", "BatteryStatus", "ChargeStatus", "ChargeState"),
        condition=take("condition", lambda v: str(v) if v is not None else None, "Condition"),
        battery_health=lenovo_health,
        firmware_version=take("firmware_version", lambda v: str(v) if v is not None else None, "FirmwareVersion", "Firmware"),
        device_chemistry=take("device_chemistry", decode_chemistry, "DeviceChemistry", "Chemistry"),
        source="Lenovo WMI",
        primary_source="Lenovo WMI",
        serial_number=take("serial_number", lambda v: str(v) if v is not None else None, "SerialNumber", "Serial"),
        barcode=take("barcode", lambda v: str(v) if v is not None else None, "BarCode", "Barcode"),
        manufacture_date=take("manufacture_date", lambda v: str(v) if v is not None else None, "ManufactureDate", "ManufacturingDate"),
        first_use_date=take("first_use_date", lambda v: str(v) if v is not None else None, "FirstUseDate"),
        design_voltage_v=take("design_voltage_v", to_volts, "DesignVoltage"),
        charge_completion_time=take("charge_completion_time", lambda v: str(v) if v is not None else None, "ChargeCompletionTime"),
        remaining_time=take("remaining_time", lambda v: str(v) if v is not None else None, "RemainingTime"),
        adapter_wattage_w=take("adapter_wattage_w", to_watts, "Adapter", "AdapterWattage", "AdapterPower"),
        lenovo_health=lenovo_health,
        provenance=provenance,
        raw_lenovo=dict(props),
    )
    data.lenovo_status = data.status
    data.lenovo_condition = data.condition
    data.stamp()
    return data


def odometer_from_props(props: dict[str, Any]) -> OdometerData:
    provenance: dict[str, str] = {}
    cls = "Lenovo_Odometer"

    def take(field: str, converter, *names: str):
        raw, key = lookup_with_key(props, *names)
        if key:
            provenance[field] = f"{cls}.{key}"
        return converter(raw) if raw is not None else None

    raw_ssd, ssd_key = lookup_with_key(
        props, "SSD_Read_Write_count", "SsdReadWriteCount"
    )
    if ssd_key:
        provenance["ssd_read_write_count"] = f"{cls}.{ssd_key}"
    reads, writes = parse_ssd_activity(str(raw_ssd) if raw_ssd is not None else None)

    return OdometerData(
        system_id=take("system_id", lambda v: str(v), "SystemID", "SystemId"),
        battery_cycles=take(
            "battery_cycles",
            parse_int,
            "Battery_cycles",
            "BatteryCycles",
            "CycleCount",
        ),
        cpu_uptime=take("cpu_uptime", lambda v: str(v), "CPU_Uptime", "CpuUptime"),
        shock_events=take("shock_events", lambda v: str(v), "Shock_events", "ShockEvents"),
        thermal_events=take("thermal_events", lambda v: str(v), "Thermal_events", "ThermalEvents"),
        ssd_read_write_count=str(raw_ssd) if raw_ssd is not None else None,
        source="Lenovo WMI",
        raw=dict(props),
        parsed_ssd_reads=reads,
        parsed_ssd_writes=writes,
        provenance=provenance,
    )


def collect_lenovo_batteries() -> tuple[list[BatteryData], OdometerData | None]:
    try:
        wmi = connect_lenovo_wmi()
    except Exception:
        # Lenovo WMI is optional. Systems without SIF/Vantage, and models that
        # do not publish this namespace, must continue with Windows WMI.
        return [], None
    if not class_exists(wmi, "Lenovo_Battery"):
        return [], None
    rows = query_class(wmi, "Lenovo_Battery")
    odometers = (
        query_class(wmi, "Lenovo_Odometer")
        if class_exists(wmi, "Lenovo_Odometer")
        else []
    )

    batteries = [battery_from_props(props) for props in rows]
    odometer = odometer_from_props(odometers[0]) if odometers else None

    if odometer and odometer.battery_cycles is not None:
        for battery in batteries:
            if battery.cycle_count is None:
                battery.cycle_count = odometer.battery_cycles
                battery.provenance["cycle_count"] = odometer.provenance.get(
                    "battery_cycles", "Lenovo_Odometer.Battery_cycles"
                )

    return batteries, odometer


def collect_lenovo() -> tuple[BatteryData | None, OdometerData | None]:
    batteries, odometer = collect_lenovo_batteries()
    return (batteries[0] if batteries else None), odometer


def warranty_from_props(
    props: dict[str, Any], source: str = "Lenovo_WarrantyElement"
) -> WarrantyElement:
    """Normalize the fields published by either Lenovo warranty WMI class."""

    def text(*names: str) -> str | None:
        value, _key = lookup_with_key(props, *names)
        return str(value).strip() if value is not None else None

    return WarrantyElement(
        element=text("Element"),
        # Product can contain a slash-delimited machine path ending in the
        # serial number. Never promote it to a user-visible title.
        name=text("Name"),
        warranty_type=text("Type"),
        description=text("Description"),
        serial_number=text("SerialNumber"),
        start_date=text("StartDate"),
        end_date=text("EndDate"),
        status=text("Status"),
        service_level=text("ServiceLevel"),
        provider=text("Provider"),
        last_update_time=text("LastUpdateTime"),
        source=source,
        raw=dict(props),
    )


def collect_lenovo_warranty() -> list[WarrantyElement]:
    """Read the dated warranty summary and its individual coverage elements."""
    try:
        wmi = connect_lenovo_wmi()
    except Exception:
        return []
    records: list[WarrantyElement] = []
    # WarrantyInformation owns the overall StartDate/EndDate. WarrantyElement
    # owns coverage descriptions and normally has no dates, so both classes
    # must be queried rather than treating one as a fallback for the other.
    for class_name in ("Lenovo_WarrantyInformation", "Lenovo_WarrantyElement"):
        if not class_exists(wmi, class_name):
            continue
        rows = query_class(wmi, class_name)
        records.extend(warranty_from_props(row, class_name) for row in rows)
    return records


def test_class(wmi, class_name: str) -> bool:
    print(f"\nTesting: {class_name}")
    rows = query_class(wmi, class_name)
    if not rows:
        print("  No instances returned.")
        return False
    for props in rows:
        print(f"  Instance found: {class_name}")
        for name, value in props.items():
            print(f"    {name}: {value}")
    return True


def main() -> None:
    try:
        wmi = connect_lenovo_wmi()
        print("Lenovo WMI connection successful")
        test_class(wmi, "Lenovo_Battery")
        test_class(wmi, "Lenovo_Odometer")
    except Exception as error:
        print(f"Lenovo WMI connection failed: {error}")


if __name__ == "__main__":
    main()
