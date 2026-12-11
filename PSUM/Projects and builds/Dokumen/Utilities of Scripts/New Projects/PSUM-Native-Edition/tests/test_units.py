from psum.collector.lenovo_wmi import battery_from_props, odometer_from_props
from psum.collector.wmi_utils import parse_number, lookup_with_key
from psum.collector.wmi_utils import (
    decode_cim_chemistry,
    decode_chemistry,
    parse_int,
    parse_pack_id,
    parse_ssd_activity,
    to_celsius,
    to_capacity_wh,
    to_percentage,
    to_volts,
    to_watts,
    to_wh,
)


def _fourcc(value: str) -> int:
    return int.from_bytes(value.encode("ascii"), "little")


def test_capacity_mwh_to_wh():
    assert to_wh(51000) == 51.0
    assert to_wh(51.0) == 51.0


def test_unsupported_capacity_and_invalid_percent_are_unavailable():
    assert to_capacity_wh(0) is None
    assert to_capacity_wh(-1) is None
    assert to_capacity_wh(51000) == 51.0
    assert to_percentage(0) == 0
    assert to_percentage(100) == 100
    assert to_percentage(255) is None
    assert to_percentage(-1) is None


def test_voltage_mv_to_v():
    assert to_volts(16390) == 16.39
    assert to_volts(16.39) == 16.39
    assert to_volts(0) is None


def test_windows_unknown_numeric_sentinels_are_unavailable():
    assert to_wh(0xFFFFFFFF) is None
    assert to_volts(0xFFFFFFFF) is None
    assert to_watts(0x80000000) is None
    assert to_watts(-0x80000000) is None


def test_battery_static_chemistry_fourcc_codes():
    assert decode_chemistry(_fourcc("LION")) == "Li-Ion"
    assert decode_chemistry("LION") == "Li-Ion"
    assert decode_chemistry(_fourcc("Li-I")) == "Li-Ion"
    assert decode_chemistry(_fourcc("NiZn")) == "NiZn"
    assert decode_chemistry(_fourcc("RAM\x00")) == "Rechargeable Alkaline-Manganese"


def test_win32_battery_chemistry_enumeration():
    assert decode_cim_chemistry(3) == "Lead Acid"
    assert decode_cim_chemistry(6) == "Li-Ion"
    assert decode_cim_chemistry(8) == "Li-Poly"
    assert decode_cim_chemistry(99) == "Unknown (99)"


def test_temperature_tenths_kelvin():
    celsius = to_celsius(3001)
    assert celsius is not None
    assert 26.0 < celsius < 28.0


def test_cycle_string():
    assert parse_int("Battery 0: 305") == 305


def test_pack_id_does_not_eat_acpi_path_digits():
    assert parse_pack_id(1) == 1
    assert parse_pack_id("2") == 2
    assert parse_pack_id(r"ACPI\PNP0C0A\1") == 1
    assert parse_pack_id(r"ACPI\PNP0C0A\0") == 0
    assert parse_int(r"ACPI\PNP0C0A\1") == 0
    assert parse_pack_id("Battery #2") == 2
    assert parse_pack_id("65W AC") is None


def test_lenovo_property_aliases():
    battery = battery_from_props(
        {
            "Design Capacity": 51000,
            "Full Charge Capacity": 51000,
            "Remaining Capacity": 46070,
            "Charge Level": 90,
            "Cycle Count": 305,
            "Voltage": 16.39,
            "Temperature": 27.0,
            "Manufacturer": "SMP",
            "BatteryHealth": "Green",
        }
    )
    assert battery.design_capacity_wh == 51.0
    assert battery.remaining_percentage == 90
    assert battery.cycle_count == 305
    assert battery.manufacturer == "SMP"
    assert battery.lenovo_health == "Green"
    assert battery.provenance["full_charge_capacity_wh"].endswith("Full Charge Capacity")


def test_odometer_aliases():
    odometer = odometer_from_props(
        {
            "SystemID": "ABC123",
            "Battery_cycles": "Battery 0: 305",
            "CPU_Uptime": "1200",
            "Shock_events": "3",
            "Thermal_events": "1",
            "SSD_Read_Write_count": "Drive 0: 119964650/112614001",
        }
    )
    assert odometer.system_id == "ABC123"
    assert odometer.battery_cycles == 305
    assert odometer.parsed_ssd_reads == 119964650
    assert odometer.parsed_ssd_writes == 112614001


def test_ssd_parse():
    assert parse_ssd_activity("Drive 0: 10/20") == (10, 20)
    assert parse_ssd_activity("unavailable") == (None, None)


def test_formatted_numbers_keep_both_separators():
    assert parse_number("1,234.56 mWh") == 1234.56
    assert parse_number("1.234,56 mWh") == 1234.56


def test_invalid_numeric_values_do_not_crash_collectors():
    for value in (float("nan"), float("inf"), float("-inf"), [], {}, [123]):
        assert parse_int(value) is None
    assert lookup_with_key({"Values": [1, 2]}, "Values") == ([1, 2], "Values")
