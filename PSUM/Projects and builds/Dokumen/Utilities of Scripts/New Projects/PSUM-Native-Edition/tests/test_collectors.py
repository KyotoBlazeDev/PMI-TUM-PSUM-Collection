from psum.collector import merge_battery, merge_packs, pack_label, pair_packs


def test_small_windows_readings_keep_milli_units():
    from psum.collector.windows_wmi import collect_windows_battery, _live_from_rows
    status = {"RemainingCapacity": 100, "DischargeRate": 100, "Discharging": True}
    battery = collect_windows_battery({"BatteryStatus": status})
    live = _live_from_rows(status, {})
    assert battery.remaining_capacity_wh == live.remaining_wh == 0.1
    assert battery.wattage == live.wattage == -0.1
from psum.collector.windows_wmi import collect_windows_batteries, collect_windows_battery
from psum.models.battery import BatteryData


def _lenovo_partial() -> BatteryData:
    return BatteryData(
        adapter=None,
        battery_id=None,
        manufacturer="SANYO",
        fru_part_number="LNV-01AV448",
        design_capacity_wh=39.96,
        full_charge_capacity_wh=22.94,
        remaining_capacity_wh=11.26,
        remaining_percentage=None,
        cycle_count=331,
        voltage=11.21,
        wattage=0.0,
        temperature_c=None,
        status="NoActivity",
        condition=None,
        battery_health="Green",
        firmware_version=None,
        device_chemistry="Li-Ion",
        source="Lenovo WMI",
        primary_source="Lenovo WMI",
        lenovo_health="Green",
        provenance={"lenovo_health": "Lenovo_Battery.BatteryHealth"},
        raw_lenovo={"BatteryHealth": "Green"},
    )


def test_windows_does_not_use_remaining_capacity_as_percent():
    raw = {
        "BatteryStaticData": {
            "DesignedCapacity": 39960,
            "DesignedVoltage": 11100,
            "ManufactureName": "SANYO",
        },
        "BatteryFullChargedCapacity": {"FullChargedCapacity": 22940},
        "BatteryStatus": {"RemainingCapacity": 11260, "Voltage": 11210, "Rate": 0},
        "BatteryCycleCount": {"CycleCount": 331},
        "BatteryTemperature": {},
        "Win32_Battery": {"EstimatedChargeRemaining": 100, "Status": "OK"},
    }
    battery = collect_windows_battery(raw)
    assert battery is not None
    assert battery.remaining_percentage == 100
    assert battery.remaining_capacity_wh == 11.26
    assert battery.full_charge_capacity_wh == 22.94
    assert battery.design_voltage_v == 11.1
    assert battery.provenance["remaining_percentage"] == "Win32_Battery.EstimatedChargeRemaining"
    assert battery.provenance["remaining_capacity_wh"] == "BatteryStatus.RemainingCapacity"


def test_windows_drops_unsupported_zero_capacities_and_invalid_percent():
    battery = collect_windows_battery(
        {
            "BatteryStaticData": {"DesignedCapacity": 0},
            "BatteryFullChargedCapacity": {"FullChargedCapacity": 0},
            "BatteryStatus": {"RemainingCapacity": 0, "Voltage": 0},
            "BatteryCycleCount": {},
            "BatteryTemperature": {},
            "Win32_Battery": {"EstimatedChargeRemaining": 255},
        }
    )
    assert battery is not None
    assert battery.design_capacity_wh is None
    assert battery.full_charge_capacity_wh is None
    assert battery.remaining_capacity_wh == 0
    assert battery.remaining_percentage is None
    assert battery.voltage is None


def test_windows_keeps_fru_and_serial_number_distinct():
    battery = collect_windows_battery(
        {
            "BatteryStaticData": {
                "PartNumber": "LNV-01AV448",
                "SerialNumber": "BATTERY-SERIAL-123",
            },
            "BatteryFullChargedCapacity": {},
            "BatteryStatus": {},
            "BatteryCycleCount": {},
            "BatteryTemperature": {},
            "Win32_Battery": {"EstimatedChargeRemaining": 50},
        }
    )
    assert battery is not None
    assert battery.fru_part_number == "LNV-01AV448"
    assert battery.serial_number == "BATTERY-SERIAL-123"


def test_windows_uses_documented_cim_chemistry_when_static_code_is_missing():
    battery = collect_windows_battery(
        {
            "BatteryStaticData": {},
            "BatteryFullChargedCapacity": {},
            "BatteryStatus": {},
            "BatteryCycleCount": {},
            "BatteryTemperature": {},
            "Win32_Battery": {"EstimatedChargeRemaining": 50, "Chemistry": 6},
        }
    )
    assert battery is not None
    assert battery.device_chemistry == "Li-Ion"
    assert battery.provenance["device_chemistry"] == "Win32_Battery.Chemistry"


def test_windows_uses_direction_specific_discharge_rate():
    battery = collect_windows_battery(
        {
            "BatteryStaticData": {},
            "BatteryFullChargedCapacity": {},
            "BatteryStatus": {
                "Discharging": True,
                "ChargeRate": 0,
                "DischargeRate": 8420,
            },
            "BatteryCycleCount": {},
            "BatteryTemperature": {},
            "Win32_Battery": {"EstimatedChargeRemaining": 50},
        }
    )
    assert battery is not None
    assert battery.wattage == -8.42
    assert battery.provenance["wattage"] == "BatteryStatus.DischargeRate"


def test_relative_capacity_is_not_mislabeled_as_wh():
    battery = collect_windows_battery(
        {
            "BatteryStaticData": {"Capabilities": 0x40000000, "DesignedCapacity": 100},
            "BatteryFullChargedCapacity": {"FullChargedCapacity": 80},
            "BatteryStatus": {"RemainingCapacity": 40, "Discharging": True, "DischargeRate": 10},
            "BatteryCycleCount": {},
            "BatteryTemperature": {},
            "Win32_Battery": {"EstimatedChargeRemaining": 50},
        }
    )
    assert battery is not None
    assert battery.relative_units is True
    assert battery.design_capacity_wh is None
    assert battery.remaining_capacity_wh is None
    assert battery.wattage is None


def test_merge_fills_only_missing_and_keeps_lenovo_health():
    windows = collect_windows_battery(
        {
            "BatteryStaticData": {},
            "BatteryFullChargedCapacity": {},
            "BatteryStatus": {},
            "BatteryCycleCount": {},
            "BatteryTemperature": {"Temperature": 3001},
            "Win32_Battery": {"EstimatedChargeRemaining": 100},
        }
    )
    merged = merge_battery(_lenovo_partial(), windows)
    assert merged is not None
    assert merged.lenovo_health == "Green"
    assert merged.remaining_percentage == 100
    assert merged.temperature_c is not None
    assert merged.fallback_used is False
    assert merged.supplement_used is True
    assert merged.source_plan is not None
    assert merged.source_plan.primary == "Lenovo WMI"
    assert "Windows WMI" in merged.source_plan.supplements
    assert "Windows" in merged.source


def test_missing_wmi_returns_none():
    assert collect_windows_battery({
        "BatteryStaticData": {},
        "BatteryFullChargedCapacity": {},
        "BatteryStatus": {},
        "BatteryCycleCount": {},
        "BatteryTemperature": {},
        "Win32_Battery": {},
    }) is None


def test_windows_collects_two_tagged_packs():
    packs = collect_windows_batteries(
        {
            "BatteryStaticData": [
                {"Tag": 1, "DesignedCapacity": 39960, "ManufactureName": "SANYO"},
                {"Tag": 2, "DesignedCapacity": 24000, "ManufactureName": "SMP"},
            ],
            "BatteryFullChargedCapacity": [
                {"Tag": 1, "FullChargedCapacity": 20100},
                {"Tag": 2, "FullChargedCapacity": 22000},
            ],
            "BatteryStatus": [
                {"Tag": 1, "RemainingCapacity": 14100, "Voltage": 12400, "Rate": 0},
                {"Tag": 2, "RemainingCapacity": 11000, "Voltage": 11200, "Rate": 0},
            ],
            "BatteryCycleCount": [
                {"Tag": 1, "CycleCount": 336},
                {"Tag": 2, "CycleCount": 120},
            ],
            "BatteryTemperature": [{}, {}],
            "Win32_Battery": [
                {"Tag": 1, "EstimatedChargeRemaining": 70},
                {"Tag": 2, "EstimatedChargeRemaining": 50},
            ],
        }
    )
    assert len(packs) == 2
    assert packs[0].design_capacity_wh == 39.96
    assert packs[0].remaining_percentage == 70
    assert packs[1].design_capacity_wh == 24.00
    assert packs[1].remaining_percentage == 50


def test_windows_joins_multiple_packs_by_instance_name_not_row_order():
    packs = collect_windows_batteries(
        {
            "BatteryStaticData": [
                {"InstanceName": "ACPI\\BAT0", "Tag": 1, "DesignedCapacity": 40000},
                {"InstanceName": "ACPI\\BAT1", "Tag": 1, "DesignedCapacity": 24000},
            ],
            "BatteryFullChargedCapacity": [
                {"InstanceName": "ACPI\\BAT1", "Tag": 1, "FullChargedCapacity": 22000},
                {"InstanceName": "ACPI\\BAT0", "Tag": 1, "FullChargedCapacity": 30000},
            ],
            "BatteryStatus": [
                {"InstanceName": "ACPI\\BAT1", "Tag": 1, "RemainingCapacity": 11000},
                {"InstanceName": "ACPI\\BAT0", "Tag": 1, "RemainingCapacity": 24000},
            ],
            "BatteryCycleCount": [],
            "BatteryTemperature": [],
            "Win32_Battery": [],
        }
    )
    assert len(packs) == 2
    assert packs[0].full_charge_capacity_wh == 30.0
    assert packs[0].remaining_capacity_wh == 24.0
    assert packs[1].full_charge_capacity_wh == 22.0
    assert packs[1].remaining_capacity_wh == 11.0


def test_windows_does_not_guess_ambiguous_multi_pack_percentage_by_order():
    packs = collect_windows_batteries(
        {
            "BatteryStaticData": [
                {"InstanceName": "ACPI\\BAT0", "Tag": 1},
                {"InstanceName": "ACPI\\BAT1", "Tag": 1},
            ],
            "BatteryFullChargedCapacity": [],
            "BatteryStatus": [],
            "BatteryCycleCount": [],
            "BatteryTemperature": [],
            "Win32_Battery": [
                {"DeviceID": "OTHER\\BAT1", "EstimatedChargeRemaining": 20},
                {"DeviceID": "OTHER\\BAT0", "EstimatedChargeRemaining": 80},
            ],
        }
    )
    assert [pack.remaining_percentage for pack in packs] == [None, None]


def test_pair_and_merge_dual_packs_by_id():
    internal = _lenovo_partial()
    internal.battery_id = 1
    slice_pack = _lenovo_partial()
    slice_pack.battery_id = 2
    slice_pack.manufacturer = "SMP"
    slice_pack.full_charge_capacity_wh = 22.0
    slice_pack.remaining_percentage = None
    windows = collect_windows_batteries(
        {
            "BatteryStaticData": [{"Tag": 1}, {"Tag": 2}],
            "BatteryFullChargedCapacity": [{}, {}],
            "BatteryStatus": [{}, {}],
            "BatteryCycleCount": [{}, {}],
            "BatteryTemperature": [{}, {}],
            "Win32_Battery": [
                {"Tag": 1, "EstimatedChargeRemaining": 70},
                {"Tag": 2, "EstimatedChargeRemaining": 33},
            ],
        }
    )
    pairs = pair_packs([internal, slice_pack], windows)
    assert len(pairs) == 2
    merged = merge_packs([internal, slice_pack], windows, primary_available=True)
    assert len(merged) == 2
    assert merged[0].remaining_percentage == 70
    assert merged[1].remaining_percentage == 33
    assert pack_label(merged[0], 0) == "Battery #1"
    assert pack_label(merged[1], 1) == "Battery #2"


def test_single_provider_row_is_not_copied_to_another_pack():
    packs = collect_windows_batteries({
        "BatteryStaticData": [
            {"Tag": 1, "DesignedCapacity": 50000},
            {"Tag": 2, "DesignedCapacity": 30000},
        ],
        "BatteryFullChargedCapacity": [
            {"Tag": 1, "FullChargedCapacity": 40000},
        ],
    })
    assert packs[0].full_charge_capacity_wh == 40.0
    assert packs[1].full_charge_capacity_wh is None


def test_single_pack_conflicting_provider_identity_is_not_joined():
    packs = collect_windows_batteries({
        "BatteryStaticData": [{"Tag": 1, "DesignedCapacity": 50000}],
        "BatteryFullChargedCapacity": [{"Tag": 2, "FullChargedCapacity": 40000}],
    })
    assert packs[0].full_charge_capacity_wh is None


def test_single_pack_joins_different_windows_identity_formats():
    packs = collect_windows_batteries({
        "BatteryStaticData": [
            {"InstanceName": r"ACPI\PNP0C0A\0_0", "Tag": 2, "DesignedCapacity": 45730},
        ],
        "BatteryStatus": [
            {"InstanceName": r"ACPI\PNP0C0A\0_0", "Tag": 2, "RemainingCapacity": 10960},
        ],
        "BatteryFullChargedCapacity": [
            {"InstanceName": r"ACPI\PNP0C0A\0_0", "Tag": 2, "FullChargedCapacity": 36640},
        ],
        "Win32_Battery": [
            {"DeviceID": "3415CelxpertLNV-5B10W13897", "EstimatedChargeRemaining": 29},
        ],
    })
    assert len(packs) == 1
    assert packs[0].remaining_percentage == 29
    assert packs[0].remaining_capacity_wh == 10.96
    assert packs[0].full_charge_capacity_wh == 36.64


def test_single_pack_same_provider_identity_conflict_is_not_joined():
    packs = collect_windows_batteries({
        "BatteryStaticData": [{"InstanceName": "BAT-A", "DesignedCapacity": 50000}],
        "BatteryFullChargedCapacity": [
            {"InstanceName": "BAT-B", "FullChargedCapacity": 40000},
        ],
    })
    assert packs[0].full_charge_capacity_wh is None


def test_conflicting_lenovo_and_windows_serials_remain_separate():
    lenovo = _lenovo_partial()
    lenovo.battery_id = 1
    lenovo.serial_number = "OLD"
    windows = _lenovo_partial()
    windows.battery_id = 2
    windows.serial_number = "NEW"
    windows.remaining_percentage = 90
    pairs = pair_packs([lenovo], [windows])
    assert pairs == [(lenovo, None), (None, windows)]
    merged = merge_packs([lenovo], [windows], primary_available=True)
    assert len(merged) == 2
    assert merged[0].remaining_percentage is None
    assert merged[1].remaining_percentage == 90


def test_unique_fru_matches_lenovo_and_windows_despite_different_pack_ids():
    lenovo = _lenovo_partial()
    lenovo.battery_id = 1
    lenovo.fru_part_number = "LNV-5B10W13897"
    lenovo.serial_number = None
    windows = _lenovo_partial()
    windows.battery_id = 2
    windows.fru_part_number = None
    windows.serial_number = "3415"
    windows.raw_windows = {"Win32_Battery": {"Name": "LNV-5B10W13897"}}
    assert pair_packs([lenovo], [windows]) == [(lenovo, windows)]
    merged = merge_packs([lenovo], [windows], primary_available=True)
    assert len(merged) == 1
    assert merged[0].battery_id == 1
    assert merged[0].windows_battery_id == 2


def test_shared_fru_does_not_guess_between_multiple_packs():
    lenovo = [_lenovo_partial(), _lenovo_partial()]
    for index, pack in enumerate(lenovo, 1):
        pack.battery_id = index
        pack.fru_part_number = "LNV-SAME"
    windows = [_lenovo_partial(), _lenovo_partial()]
    for index, pack in enumerate(windows, 3):
        pack.battery_id = index
        pack.fru_part_number = None
        pack.raw_windows = {"Win32_Battery": {"Name": "LNV-SAME"}}
    assert all(left is None or right is None for left, right in pair_packs(lenovo, windows))
