"""Windows ACPI / CIM battery collector (``root\\wmi`` + ``Win32_Battery``).

Percentage is taken ONLY from ``Win32_Battery.EstimatedChargeRemaining``.
``BatteryStatus.RemainingCapacity`` is energy (mWh), never a percent.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from psum.collector.wmi_utils import (
    decode_cim_chemistry,
    decode_chemistry,
    lookup_with_key,
    parse_int,
    parse_number,
    parse_pack_id,
    query_class,
    to_celsius,
    to_percentage,
)
from psum.models.battery import BatteryData


def _milli_units(value):
    """Windows battery fields use milli-units even for readings below 200."""
    number = parse_number(value)
    if number is None or number == 0xFFFFFFFF or abs(number) == 0x80000000:
        return None
    return number / 1000.0


def _positive_milli_units(value):
    number = _milli_units(value)
    return number if number is not None and number > 0 else None


BATTERY_UNKNOWN_RATE = 0x80000000
BATTERY_CAPACITY_RELATIVE = 0x40000000


def connect_wmi(namespace: str = r"root\WMI"):
    import win32com.client

    locator = win32com.client.Dispatch("WbemScripting.SWbemLocator")
    return locator.ConnectServer(".", namespace)


def _first(rows: list[dict]) -> dict:
    return rows[0] if rows else {}


def collect_windows_raw_all() -> dict[str, list[dict[str, Any]]]:
    wmi = connect_wmi(r"root\WMI")
    cim = connect_wmi(r"root\cimv2")
    return {
        "BatteryStaticData": query_class(wmi, "BatteryStaticData"),
        "BatteryFullChargedCapacity": query_class(wmi, "BatteryFullChargedCapacity"),
        "BatteryStatus": query_class(wmi, "BatteryStatus"),
        "BatteryCycleCount": query_class(wmi, "BatteryCycleCount"),
        "BatteryTemperature": query_class(wmi, "BatteryTemperature"),
        "Win32_Battery": query_class(cim, "Win32_Battery"),
    }


def collect_windows_live_raw_all() -> dict[str, list[dict[str, Any]]]:
    """Query only dynamic classes needed by the live meter."""
    wmi = connect_wmi(r"root\WMI")
    cim = connect_wmi(r"root\cimv2")
    return {
        "BatteryStatus": query_class(wmi, "BatteryStatus"),
        "Win32_Battery": query_class(cim, "Win32_Battery"),
    }


def collect_windows_raw() -> dict[str, dict[str, Any]]:
    groups = collect_windows_raw_all()
    return {name: _first(rows) for name, rows in groups.items()}


def _device_key(props: dict[str, Any]) -> tuple[str, str] | None:
    """Return the provider and its device identity, never a battery tag.

    Battery tags are scoped to a battery device and can collide on systems with
    more than one slot.  InstanceName (root\\WMI) and DeviceID (root\\cimv2)
    are the keys exposed by their respective providers.
    """
    for name in ("InstanceName", "DeviceID"):
        value = props.get(name)
        if value is not None and str(value).strip() != "":
            return name, str(value).strip().casefold()
    return None


def _battery_tag(props: dict[str, Any]) -> str | None:
    for name in ("Tag", "BatteryTag"):
        value = props.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _pick_related(
    rows: list[dict[str, Any]],
    anchor: dict[str, Any],
    *,
    single_pack: bool = False,
) -> dict[str, Any]:
    """Join provider rows without relying on unspecified enumeration order."""
    device_key = _device_key(anchor)
    if device_key:
        matches = [row for row in rows if _device_key(row) == device_key]
        if len(matches) == 1:
            return matches[0]

    # A tag is safe only when it selects exactly one row.  Microsoft documents
    # that tags from separate battery devices may be identical.
    tag = _battery_tag(anchor)
    if tag:
        matches = [
            row for row in rows
            if _battery_tag(row) == tag
            and not (
                device_key and _device_key(row)
                and _device_key(row)[0] == device_key[0]
                and _device_key(row) != device_key
            )
        ]
        if len(matches) == 1:
            return matches[0]

    # A lone provider row can be used only for a lone known pack, and never
    # when either identity explicitly contradicts the anchor.
    if single_pack and len(rows) == 1:
        row = rows[0]
        row_key = _device_key(row)
        row_tag = _battery_tag(row)
        if not (
            device_key and row_key and device_key[0] == row_key[0]
            and device_key != row_key
        ) and not (
            tag and row_tag and tag != row_tag
        ):
            return row
    return {}


def _battery_wattage(
    status: dict[str, Any],
    *,
    charging: bool | None,
    discharging: bool | None,
) -> tuple[float | None, str | None]:
    """Select and sign the WMI rate that matches the current battery state."""
    if discharging and not charging:
        candidates = (("DischargeRate", -1), ("Rate", 0))
    elif charging and not discharging:
        candidates = (("ChargeRate", 1), ("Rate", 0))
    else:
        candidates = (("Rate", 0), ("ChargeRate", 1), ("DischargeRate", -1))

    zero: tuple[float, str] | None = None
    for name, direction in candidates:
        raw_value = parse_number(status.get(name))
        if raw_value is None or abs(raw_value) == BATTERY_UNKNOWN_RATE:
            continue
        value = _milli_units(raw_value)
        if value is None:
            continue
        if direction:
            value = abs(value) * direction
        if value != 0:
            return value, f"BatteryStatus.{name}"
        zero = (value, f"BatteryStatus.{name}")
    return zero if zero is not None else (None, None)


def collect_windows_batteries(
    raw_lists: dict[str, list[dict[str, Any]]] | None = None,
) -> list[BatteryData]:
    """One BatteryData per ACPI Tag / Win32_Battery instance."""
    groups = raw_lists if raw_lists is not None else collect_windows_raw_all()
    static_rows = groups.get("BatteryStaticData") or []
    win32_rows = groups.get("Win32_Battery") or []
    anchors = static_rows or win32_rows
    single_pack = len(anchors) == 1
    packs: list[BatteryData] = []
    for anchor in anchors:
        raw = {
            "BatteryStaticData": (
                anchor if static_rows else _pick_related(static_rows, anchor, single_pack=single_pack)
            ),
            "BatteryFullChargedCapacity": _pick_related(
                groups.get("BatteryFullChargedCapacity") or [], anchor, single_pack=single_pack
            ),
            "BatteryStatus": _pick_related(groups.get("BatteryStatus") or [], anchor, single_pack=single_pack),
            "BatteryCycleCount": _pick_related(
                groups.get("BatteryCycleCount") or [], anchor, single_pack=single_pack
            ),
            "BatteryTemperature": _pick_related(
                groups.get("BatteryTemperature") or [], anchor, single_pack=single_pack
            ),
            "Win32_Battery": _pick_related(win32_rows, anchor, single_pack=single_pack),
        }
        if not static_rows:
            raw["Win32_Battery"] = anchor
        battery = collect_windows_battery(raw)
        if battery is not None:
            packs.append(battery)
    return packs


def collect_windows_battery(raw: dict[str, dict[str, Any]] | None = None) -> BatteryData | None:
    groups = raw if raw is not None else collect_windows_raw()
    if not any(groups.values()):
        return None

    provenance: dict[str, str] = {}

    def take(field: str, class_name: str, converter, *names: str):
        raw_value, key = lookup_with_key(groups.get(class_name, {}), *names)
        if key:
            provenance[field] = f"{class_name}.{key}"
        if raw_value is None:
            return None
        return converter(raw_value)

    remaining_pct = take(
        "remaining_percentage",
        "Win32_Battery",
        to_percentage,
        "EstimatedChargeRemaining",
    )
    remaining_wh = take(
        "remaining_capacity_wh",
        "BatteryStatus",
        _milli_units,
        "RemainingCapacity",
    )
    full_wh = take(
        "full_charge_capacity_wh",
        "BatteryFullChargedCapacity",
        _positive_milli_units,
        "FullChargedCapacity",
        "FullChargeCapacity",
    )
    capabilities = parse_int((groups.get("BatteryStaticData") or {}).get("Capabilities"))
    relative_units = bool(capabilities is not None and capabilities & BATTERY_CAPACITY_RELATIVE)

    charging = _as_bool(take("charging", "BatteryStatus", lambda v: v, "Charging"))
    discharging = _as_bool(take("discharging", "BatteryStatus", lambda v: v, "Discharging"))
    if charging in (True, 1, "True", "true"):
        charge_status = "Charging"
        provenance["status"] = "BatteryStatus.Charging"
    elif discharging in (True, 1, "True", "true"):
        charge_status = "Discharging"
        provenance["status"] = "BatteryStatus.Discharging"
    else:
        charge_status = take("status", "Win32_Battery", lambda v: str(v) if v is not None else None, "Status")

    wattage, wattage_source = _battery_wattage(
        groups.get("BatteryStatus", {}),
        charging=charging,
        discharging=discharging,
    )
    if wattage_source:
        provenance["wattage"] = wattage_source
    if relative_units:
        # These values are arbitrary units, not Wh/W. Do not mislabel or use them
        # in health, runtime, or resistance calculations.
        remaining_wh = None
        full_wh = None
        wattage = None
        for field in ("remaining_capacity_wh", "full_charge_capacity_wh", "design_capacity_wh", "wattage"):
            provenance.pop(field, None)

    chemistry = take(
        "device_chemistry", "BatteryStaticData", decode_chemistry, "Chemistry"
    )
    if chemistry is None:
        chemistry = take(
            "device_chemistry", "Win32_Battery", decode_cim_chemistry, "Chemistry"
        )

    temperature_c = take("temperature_c", "BatteryTemperature", to_celsius, "Temperature")
    power_online = _as_bool(take("power_online", "BatteryStatus", lambda v: v, "PowerOnline"))

    data = BatteryData(
        adapter=None,
        battery_id=take("battery_id", "BatteryStaticData", parse_pack_id, "Tag"),
        manufacturer=take("manufacturer", "BatteryStaticData", lambda v: str(v) if v is not None else None, "ManufactureName", "Manufacturer"),
        fru_part_number=take(
            "fru_part_number",
            "BatteryStaticData",
            lambda v: str(v) if v is not None else None,
            "FRUPartNumber",
            "FRU",
            "PartNumber",
        ),
        design_capacity_wh=(
            None
            if relative_units
            else take("design_capacity_wh", "BatteryStaticData", _positive_milli_units, "DesignedCapacity", "DesignCapacity")
        ),
        full_charge_capacity_wh=full_wh,
        remaining_capacity_wh=remaining_wh,
        remaining_percentage=remaining_pct,
        cycle_count=take("cycle_count", "BatteryCycleCount", parse_int, "CycleCount"),
        voltage=take("voltage", "BatteryStatus", _positive_milli_units, "Voltage"),
        wattage=wattage,
        temperature_c=temperature_c,
        status=charge_status,
        condition=None,
        battery_health=None,
        firmware_version=None,
        device_chemistry=chemistry,
        source="Windows WMI",
        primary_source="Windows WMI",
        serial_number=take("serial_number", "BatteryStaticData", lambda v: str(v) if v is not None else None, "SerialNumber"),
        design_voltage_v=take(
            "design_voltage_v",
            "BatteryStaticData",
            _positive_milli_units,
            "DesignedVoltage",
            "DesignVoltage",
        ),
        default_alert1_wh=(
            None if relative_units else take(
                "default_alert1_wh", "BatteryStaticData", _milli_units, "DefaultAlert1"
            )
        ),
        default_alert2_wh=(
            None if relative_units else take(
                "default_alert2_wh", "BatteryStaticData", _milli_units, "DefaultAlert2"
            )
        ),
        provenance=provenance,
        raw_windows=groups,
        relative_units=relative_units,
        windows_battery_id=take("windows_battery_id", "BatteryStaticData", parse_pack_id, "Tag"),
        charging=charging,
        discharging=discharging,
        power_online=power_online,
        temperature_from_windows=temperature_c is not None,
    )
    data.stamp()
    return data


@dataclass
class WindowsLiveStatus:
    """Live ACPI fields from BatteryStatus + Win32_Battery. Not Lenovo snapshot."""

    charging: bool | None = None
    discharging: bool | None = None
    power_online: bool | None = None
    remaining_pct: int | None = None
    voltage: float | None = None
    wattage: float | None = None
    wattage_source: str | None = None
    remaining_wh: float | None = None
    status_text: str | None = None
    status_source: str | None = None
    tag: str | None = None
    battery_id: int | None = None


def _as_bool(value) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes"}:
        return True
    if text in {"0", "false", "no"}:
        return False
    return None


def _live_from_rows(
    status: dict[str, Any],
    win32: dict[str, Any],
) -> WindowsLiveStatus:
    charging = _as_bool(status.get("Charging"))
    discharging = _as_bool(status.get("Discharging"))
    power_online = _as_bool(status.get("PowerOnline"))
    watts, wattage_source = _battery_wattage(
        status,
        charging=charging,
        discharging=discharging,
    )
    status_source = None
    if watts is not None and watts < -0.5:
        text = "Discharging"
        status_source = "BatteryStatus.Rate"
    elif discharging and not charging:
        text = "Discharging"
        status_source = "BatteryStatus.Discharging"
    elif charging and not discharging:
        text = "Charging"
        status_source = "BatteryStatus.Charging"
    elif discharging:
        text = "Discharging"
        status_source = "BatteryStatus.Discharging"
    elif charging:
        text = "Charging"
        status_source = "BatteryStatus.Charging"
    else:
        text = str(win32.get("Status")) if win32.get("Status") is not None else None
        if text is not None:
            status_source = "Win32_Battery.Status"
    tag = _battery_tag(status) or _battery_tag(win32)
    return WindowsLiveStatus(
        charging=charging,
        discharging=discharging,
        power_online=power_online,
        remaining_pct=to_percentage(win32.get("EstimatedChargeRemaining")),
        voltage=_positive_milli_units(status.get("Voltage")),
        wattage=watts,
        wattage_source=wattage_source,
        remaining_wh=_milli_units(status.get("RemainingCapacity")),
        status_text=text,
        status_source=status_source,
        tag=tag,
        battery_id=parse_pack_id(tag),
    )


def collect_windows_live_statuses() -> list[WindowsLiveStatus]:
    try:
        groups = collect_windows_live_raw_all()
    except Exception:
        return []
    status_rows = groups.get("BatteryStatus") or []
    win32_rows = groups.get("Win32_Battery") or []
    anchors = status_rows or win32_rows
    single_pack = len(anchors) == 1
    lives: list[WindowsLiveStatus] = []
    for anchor in anchors:
        status = anchor if status_rows else _pick_related(status_rows, anchor, single_pack=single_pack)
        win32 = _pick_related(win32_rows, anchor, single_pack=single_pack)
        if not status_rows:
            win32 = anchor
        lives.append(_live_from_rows(status, win32))
    return lives


def collect_windows_live_status() -> WindowsLiveStatus | None:
    lives = collect_windows_live_statuses()
    return lives[0] if lives else None


def apply_live_to_packs(
    batteries: list[BatteryData],
    lives: list[WindowsLiveStatus],
) -> list[BatteryData]:
    """Overlay only unambiguous per-pack ACPI readings."""
    pack_ids = [
        battery.windows_battery_id
        if battery.windows_battery_id is not None else battery.battery_id
        for battery in batteries
    ]
    live_ids = [
        live.battery_id if live.battery_id is not None else parse_pack_id(live.tag)
        for live in lives
    ]
    for battery in batteries:
        match: int | None = None
        bid = (
            battery.windows_battery_id
            if battery.windows_battery_id is not None else battery.battery_id
        )
        if bid is not None and pack_ids.count(bid) == live_ids.count(bid) == 1:
            match = live_ids.index(bid)
        elif len(batteries) == len(lives) == 1 and (
            bid is None or live_ids[0] is None
        ):
            # An unlabelled singleton is safe only when neither side gives a
            # contradictory pack number.
            match = 0
        if match is not None:
            apply_windows_live(battery, lives[match])
        else:
            # Do not keep displaying an earlier live reading as current after
            # this pack disappears from the WMI result set.
            battery.charging = None
            battery.discharging = None
            battery.power_online = None
            battery.remaining_percentage = None
            battery.remaining_capacity_wh = None
            battery.voltage = None
            battery.wattage = None
            battery.status = "Unknown"
            battery.remaining_time = None
            battery.charge_completion_time = None
            for field in (
                "remaining_percentage", "remaining_capacity_wh", "voltage",
                "wattage", "status", "remaining_time", "charge_completion_time",
            ):
                battery.provenance.pop(field, None)
                battery.field_updated_at.pop(field, None)
    return batteries


def apply_windows_live(battery: BatteryData, live: WindowsLiveStatus) -> BatteryData:
    """Overlay live Windows fields onto the current pack. Lenovo identity stays."""
    battery.charging = live.charging
    battery.discharging = live.discharging
    battery.power_online = live.power_online
    if live.remaining_pct is not None:
        battery.remaining_percentage = live.remaining_pct
        battery.provenance["remaining_percentage"] = "Win32_Battery.EstimatedChargeRemaining"
    else:
        battery.remaining_percentage = None
        battery.provenance.pop("remaining_percentage", None)
        battery.field_updated_at.pop("remaining_percentage", None)
    updated_at = datetime.now(timezone.utc)
    if live.remaining_wh is not None and not battery.relative_units:
        battery.remaining_capacity_wh = live.remaining_wh
        battery.provenance["remaining_capacity_wh"] = "BatteryStatus.RemainingCapacity"
        battery.field_updated_at["remaining_capacity_wh"] = updated_at
    else:
        battery.remaining_capacity_wh = None
        battery.provenance.pop("remaining_capacity_wh", None)
        battery.field_updated_at.pop("remaining_capacity_wh", None)
    if live.voltage is not None:
        battery.voltage = live.voltage
        battery.provenance["voltage"] = "BatteryStatus.Voltage"
        battery.field_updated_at["voltage"] = updated_at
    else:
        battery.voltage = None
        battery.provenance.pop("voltage", None)
        battery.field_updated_at.pop("voltage", None)
    if live.wattage is not None and not battery.relative_units:
        battery.wattage = live.wattage
        battery.provenance["wattage"] = live.wattage_source or "BatteryStatus.Rate"
        battery.field_updated_at["wattage"] = updated_at
    else:
        battery.wattage = None
        battery.provenance.pop("wattage", None)
        battery.field_updated_at.pop("wattage", None)
    if live.status_text:
        battery.status = live.status_text
        if live.status_source:
            battery.provenance["status"] = live.status_source
        elif live.discharging:
            battery.provenance["status"] = "BatteryStatus.Discharging"
        elif live.charging:
            battery.provenance["status"] = "BatteryStatus.Charging"
        else:
            battery.provenance["status"] = "Win32_Battery.Status"
        battery.field_updated_at["status"] = updated_at
    else:
        battery.status = "Unknown"
        battery.provenance.pop("status", None)
        battery.field_updated_at.pop("status", None)
    for field in ("remaining_time", "charge_completion_time"):
        setattr(battery, field, None)
        battery.provenance.pop(field, None)
        battery.field_updated_at.pop(field, None)
    if live.remaining_pct is not None:
        battery.field_updated_at["remaining_percentage"] = updated_at
    battery.collected_at = updated_at
    if live.power_online is True and not (battery.adapter or "").strip():
        battery.adapter = "AC power"
    battery.supplement_used = True
    return battery


def main() -> None:
    try:
        battery = collect_windows_battery()
        print("Windows WMI collection complete")
        print(battery)
    except Exception as error:
        print(f"Windows WMI connection failed: {error}")


if __name__ == "__main__":
    main()
