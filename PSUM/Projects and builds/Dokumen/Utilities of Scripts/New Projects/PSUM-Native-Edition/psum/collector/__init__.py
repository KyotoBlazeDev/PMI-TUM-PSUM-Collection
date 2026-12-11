from __future__ import annotations

from dataclasses import dataclass

from psum.models.battery import BatteryData, example_battery
from psum.models.odometer import OdometerData
from psum.models.system import SystemInfo


FILLABLE_FIELDS = (
    "adapter",
    "battery_id",
    "manufacturer",
    "fru_part_number",
    "design_capacity_wh",
    "full_charge_capacity_wh",
    "remaining_capacity_wh",
    "remaining_percentage",
    "cycle_count",
    "voltage",
    "wattage",
    "temperature_c",
    "status",
    "condition",
    "firmware_version",
    "device_chemistry",
    "serial_number",
    "barcode",
    "manufacture_date",
    "first_use_date",
    "design_voltage_v",
    "charge_completion_time",
    "remaining_time",
    "adapter_wattage_w",
    "default_alert1_wh",
    "default_alert2_wh",
)


def merge_battery(
    primary: BatteryData | None,
    secondary: BatteryData | None,
    *,
    primary_available: bool | None = None,
    primary_name: str = "Lenovo WMI",
    secondary_name: str = "Windows WMI",
) -> BatteryData | None:
    """Fill only empty primary fields. Never overwrite Lenovo health or a set value.

    Windows is a *supplement* when Lenovo already produced a battery object.
    Windows is a *fallback* only when the primary collector failed.
    """
    from psum.analysis.quality import classify_source_plan

    filled: list[str] = []

    if primary is None:
        if secondary is None:
            return None
        plan = classify_source_plan(
            primary_available=False if primary_available is None else primary_available,
            primary_name=primary_name,
            secondary_available=True,
            secondary_name=secondary_name,
            filled_fields=list(FILLABLE_FIELDS),
        )
        secondary.source_plan = plan
        secondary.fallback_used = plan.fallback_used
        secondary.supplement_used = plan.supplement_used
        secondary.primary_source = plan.fallback or secondary.source
        secondary.source = plan.label_data_sources()
        return secondary

    if secondary is None:
        plan = classify_source_plan(
            primary_available=True,
            primary_name=primary.primary_source or primary_name,
            secondary_available=False,
            secondary_name=secondary_name,
            filled_fields=[],
        )
        primary.source_plan = plan
        primary.fallback_used = False
        primary.supplement_used = False
        return primary

    for field in FILLABLE_FIELDS:
        if getattr(primary, field) is None and getattr(secondary, field) is not None:
            setattr(primary, field, getattr(secondary, field))
            source = secondary.provenance.get(field, secondary.source)
            primary.provenance[field] = source
            filled.append(field)

    # Live Windows state is authoritative even when Lenovo supplied the main
    # object.  Lenovo's status/condition remain available separately as cached
    # explanatory evidence.
    for field in ("charging", "discharging", "power_online"):
        setattr(primary, field, getattr(secondary, field))
    primary.windows_battery_id = (
        secondary.windows_battery_id
        if secondary.windows_battery_id is not None else secondary.battery_id
    )
    if secondary.temperature_from_windows and secondary.temperature_c is not None:
        primary.temperature_c = secondary.temperature_c
        primary.temperature_from_windows = True
        primary.provenance["temperature_c"] = secondary.provenance.get(
            "temperature_c", "Windows WMI"
        )

    if secondary.raw_windows and not primary.raw_windows:
        primary.raw_windows = secondary.raw_windows
    if secondary.raw_lenovo and not primary.raw_lenovo:
        primary.raw_lenovo = secondary.raw_lenovo

    available = True if primary_available is None else primary_available
    plan = classify_source_plan(
        primary_available=available,
        primary_name=primary.primary_source or primary_name,
        secondary_available=True,
        secondary_name=secondary_name,
        filled_fields=filled,
    )
    primary.source_plan = plan
    primary.fallback_used = plan.fallback_used
    primary.supplement_used = plan.supplement_used
    primary.primary_source = plan.primary
    primary.source = plan.label_data_sources()
    return primary


def pack_key(battery: BatteryData) -> str | None:
    if battery.battery_id is not None:
        return f"id:{battery.battery_id}"
    if battery.serial_number:
        return f"sn:{battery.serial_number}"
    if battery.barcode:
        return f"bc:{battery.barcode}"
    return None


def pair_packs(
    primary: list[BatteryData],
    secondary: list[BatteryData],
) -> list[tuple[BatteryData | None, BatteryData | None]]:
    """Pair packs only on compatible identity, never enumeration order."""
    def normalized(value: str | None) -> str | None:
        return value.strip().casefold() if value and value.strip() else None

    def fru_name(pack: BatteryData) -> str | None:
        # Lenovo exposes the FRU directly; Win32_Battery commonly exposes the
        # same LNV-prefixed name even when its ACPI tag numbering differs.
        value = normalized(pack.fru_part_number)
        if value:
            return value
        win32 = pack.raw_windows.get("Win32_Battery", {})
        name = normalized(win32.get("Name")) if isinstance(win32, dict) else None
        return name if name and name.startswith("lnv-") else None

    def unique_fru_match(left: BatteryData, right: BatteryData) -> bool:
        name = fru_name(left)
        return bool(
            name and name == fru_name(right)
            and sum(fru_name(pack) == name for pack in primary) == 1
            and sum(fru_name(pack) == name for pack in secondary) == 1
        )

    def compatible(left: BatteryData, right: BatteryData) -> bool:
        left_serial, right_serial = normalized(left.serial_number), normalized(right.serial_number)
        if left_serial and right_serial and left_serial != right_serial:
            return False
        left_barcode, right_barcode = normalized(left.barcode), normalized(right.barcode)
        if left_barcode and right_barcode and left_barcode != right_barcode:
            return False
        if (
            left.battery_id is not None and right.battery_id is not None
            and left.battery_id != right.battery_id
            and not (left_serial and left_serial == right_serial)
            and not unique_fru_match(left, right)
        ):
            return False
        return True

    def match_rank(left: BatteryData, right: BatteryData) -> int:
        if not compatible(left, right):
            return 0
        left_serial, right_serial = normalized(left.serial_number), normalized(right.serial_number)
        if left_serial and left_serial == right_serial:
            return 4
        if unique_fru_match(left, right):
            return 3
        if left.battery_id is not None and left.battery_id == right.battery_id:
            return 2
        left_barcode, right_barcode = normalized(left.barcode), normalized(right.barcode)
        if left_barcode and left_barcode == right_barcode:
            return 1
        return 0

    used: set[int] = set()
    pairs: list[tuple[BatteryData | None, BatteryData | None]] = []
    for pack in primary:
        match: int | None = None
        ranked = [
            (match_rank(pack, other), index)
            for index, other in enumerate(secondary)
            if index not in used
        ]
        best_rank = max((rank for rank, _ in ranked), default=0)
        candidates = [index for rank, index in ranked if rank == best_rank and rank > 0]
        if len(candidates) == 1:
            match = candidates[0]
        elif len(primary) == len(secondary) == 1 and compatible(pack, secondary[0]):
            # One unlabelled pack on each side can be supplemented safely when
            # there is no contradictory identity at all.
            match = 0
        if match is not None:
            used.add(match)
            pairs.append((pack, secondary[match]))
        else:
            pairs.append((pack, None))
    for index, other in enumerate(secondary):
        if index not in used:
            pairs.append((None, other))
    return pairs


def merge_packs(
    primary: list[BatteryData],
    secondary: list[BatteryData],
    *,
    primary_available: bool,
    primary_name: str = "Lenovo WMI",
    secondary_name: str = "Windows WMI",
) -> list[BatteryData]:
    merged: list[BatteryData] = []
    primary_serials = [
        pack.serial_number.strip().casefold()
        for pack in primary
        if pack.serial_number and pack.serial_number.strip()
    ]
    secondary_serials = [
        pack.serial_number.strip().casefold()
        for pack in secondary
        if pack.serial_number and pack.serial_number.strip()
    ]
    for left, right in pair_packs(primary, secondary):
        pack = merge_battery(
            left,
            right,
            primary_available=primary_available and left is not None,
            primary_name=primary_name,
            secondary_name=secondary_name,
        )
        if pack is not None:
            if left is not None and right is not None:
                left_serial = (left.serial_number or "").strip().casefold()
                right_serial = (right.serial_number or "").strip().casefold()
                pack.lenovo_identity_verified = bool(
                    left_serial
                    and left_serial == right_serial
                    and primary_serials.count(left_serial) == 1
                    and secondary_serials.count(right_serial) == 1
                )
                pack.stale_lenovo_snapshot = bool(
                    left_serial and right_serial and left_serial != right_serial
                )
            merged.append(pack)
    return merged


def pack_label(battery: BatteryData, index: int) -> str:
    number = battery.battery_id if battery.battery_id not in (None, 0) else index + 1
    return f"Battery #{number}"


@dataclass
class CollectionResult:
    battery: BatteryData
    odometer: OdometerData | None
    system: SystemInfo | None
    errors: list[str]
    warnings: list[str] | None = None
    policy: object | None = None
    batteries: list[BatteryData] | None = None
    warranty: list[object] | None = None


def collect_live() -> tuple[BatteryData, OdometerData | None, str]:
    result = collect_all()
    return result.battery, result.odometer, result.battery.source


def collect_all() -> CollectionResult:
    battery = None
    odometer = None
    system = None
    errors: list[str] = []
    warnings: list[str] = []
    warranty: list[object] = []

    from psum.collector.presence import POLICY_HINT, VANTAGE_HINT, probe_lenovo
    from psum.collector.vantage_policy import (
        as_local_time,
        read_vantage_policy,
        stamp_battery_update,
    )

    presence = probe_lenovo()
    warnings.extend(presence.warnings)
    policy = read_vantage_policy()
    if policy.present and policy.wmi_battery_enabled is False:
        warnings.append(
            "Commercial Vantage policy wmi-battery is off. "
            "Lenovo WMI will not be updated."
        )
        warnings.append(POLICY_HINT)
    elif policy.present and policy.wmi_battery_enabled:
        pass
    elif policy.error and "not found" in (policy.error or "").lower():
        warnings.append(VANTAGE_HINT)

    lenovo_ok = False
    lenovo_packs: list[BatteryData] = []
    try:
        from psum.collector.lenovo_wmi import collect_lenovo_batteries

        lenovo_packs, odometer = collect_lenovo_batteries()
        battery = lenovo_packs[0] if lenovo_packs else None
        lenovo_ok = battery is not None
        if not lenovo_ok and presence.namespace_ok:
            warnings.append(
                "Lenovo WMI connected, but no battery instance was mapped."
            )
        elif len(lenovo_packs) > 1:
            warnings.append(f"Detected {len(lenovo_packs)} Lenovo battery instances.")
    except Exception as error:
        errors.append(f"Lenovo WMI: {error}")
        if not presence.warnings:
            warnings.append(
                "Lenovo SIF/Vantage WMI is unavailable. "
                "Install System Interface Foundation and Vantage, then reboot."
            )

    try:
        from psum.collector.lenovo_wmi import collect_lenovo_warranty

        warranty = collect_lenovo_warranty()
    except Exception as error:
        errors.append(f"Lenovo warranty WMI: {error}")

    windows_packs: list[BatteryData] = []
    merged_packs: list[BatteryData] = []
    try:
        from psum.collector.windows_wmi import collect_windows_batteries

        windows_packs = collect_windows_batteries()
        if len(windows_packs) > 1:
            warnings.append(f"Detected {len(windows_packs)} Windows battery instances.")
        if lenovo_packs or windows_packs:
            merged_packs = merge_packs(
                lenovo_packs,
                windows_packs,
                primary_available=lenovo_ok,
            )
            battery = merged_packs[0] if merged_packs else None
        else:
            merged_packs = []
            battery = merge_battery(
                battery,
                None,
                primary_available=lenovo_ok,
            )
    except Exception as error:
        errors.append(f"Windows WMI: {error}")
        merged_packs = list(lenovo_packs)
        if battery is None and merged_packs:
            battery = merged_packs[0]

    try:
        from psum.collector.system_wmi import collect_system_info

        system = collect_system_info()
    except Exception as error:
        errors.append(f"System WMI: {error}")

    # GetSystemPowerStatus is system-wide.  It is safe as pack evidence only
    # when the machine exposes a single battery.
    if battery is not None and len(merged_packs) <= 1:
        from psum.collector.system_power import (
            apply_system_power_fallback,
            collect_system_power_status,
        )

        apply_system_power_fallback(battery, collect_system_power_status())

    if battery is None:
        raise RuntimeError(" ; ".join(errors) or "No battery data source available")
    if not merged_packs:
        merged_packs = [battery]

    from psum.analysis.quality import catalog_fields, classify_source_plan

    for pack in merged_packs:
        pack.stamp()
        if pack.source_plan is None:
            pack.source_plan = classify_source_plan(
                primary_available=bool(pack.raw_lenovo) or (pack.primary_source == "Lenovo WMI"),
                primary_name=pack.primary_source,
                secondary_available=bool(pack.raw_windows),
                secondary_name="Windows WMI",
                filled_fields=[],
            )
        pack.quality = catalog_fields(pack)

    stamp_battery_update(policy, battery.raw_lenovo)
    # Vantage schedules and Task Scheduler values are displayed in local time.
    # Keep the PSUM query display on the same clock while history remains UTC.
    policy.psum_queried_at = as_local_time(battery.collected_at)
    return CollectionResult(
        battery=battery,
        odometer=odometer,
        system=system,
        errors=errors,
        warnings=warnings,
        policy=policy,
        batteries=merged_packs,
        warranty=warranty,
    )


def collect_battery() -> tuple[BatteryData, OdometerData | None]:
    try:
        result = collect_all()
        return result.battery, result.odometer
    except Exception:
        return example_battery(), None
