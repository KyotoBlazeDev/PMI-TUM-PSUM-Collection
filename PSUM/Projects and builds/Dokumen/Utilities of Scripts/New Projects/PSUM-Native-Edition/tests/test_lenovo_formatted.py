from psum.analysis.health import analyze_health
from psum.collector.lenovo_wmi import battery_from_props
from psum.collector.wmi_utils import parse_number, to_celsius, to_volts, to_wh, to_watts


LENOVO_DUMP = {
    "Adapter": "65W AC",
    "BarCode": "1ZJTD22C81D",
    "BatteryHealth": "Green",
    "BatteryID": "1",
    "ChargeCompletionTime": "32 minutes",
    "Condition": "Normal",
    "CycleCount": "333",
    "DesignCapacity": "39,96Wh",
    "DesignVoltage": "11,1V",
    "DeviceChemistry": "Li-Ion",
    "FirmwareVersion": "0000-0000-0000-0000",
    "FirstUseDate": "03/13/2012",
    "FRUPartNumber": "LNV-01AV448",
    "FullChargeCapacity": "22,94Wh",
    "ManufactureDate": "04/05/2025",
    "Manufacturer": "SANYO",
    "RemainingCapacity": "10,04Wh",
    "RemainingPercentage": "43%",
    "RemainingTime": "null",
    "Status": "Charging",
    "Temperature": "23℃",
    "Voltage": "12,4V",
    "Wattage": "26,65W",
}


def test_locale_capacity_strings():
    assert to_wh("39,96Wh") == 39.96
    assert to_wh("22,94Wh") == 22.94
    assert to_wh("10,04Wh") == 10.04
    assert to_wh(39960) == 39.96


def test_locale_electrical_and_temp():
    assert to_volts("12,4V") == 12.4
    assert to_volts("11,1V") == 11.1
    assert to_watts("26,65W") == 26.65
    assert to_watts("65W AC") == 65.0
    assert to_celsius("23℃") == 23.0
    assert parse_number("43%") == 43.0
    assert parse_number("null") is None


def test_real_lenovo_battery_dump():
    battery = battery_from_props(LENOVO_DUMP)
    assert battery.remaining_percentage == 43
    assert battery.remaining_capacity_wh == 10.04
    assert battery.full_charge_capacity_wh == 22.94
    assert battery.design_capacity_wh == 39.96
    assert battery.cycle_count == 333
    assert battery.voltage == 12.4
    assert battery.design_voltage_v == 11.1
    assert battery.wattage == 26.65
    assert battery.temperature_c == 23.0
    assert battery.status == "Charging"
    assert battery.condition == "Normal"
    assert battery.lenovo_health == "Green"
    assert battery.manufacturer == "SANYO"
    assert battery.device_chemistry == "Li-Ion"
    assert battery.provenance["device_chemistry"] == "Lenovo_Battery.DeviceChemistry"
    assert battery.fru_part_number == "LNV-01AV448"
    assert battery.barcode == "1ZJTD22C81D"
    assert battery.adapter == "65W AC"
    assert battery.adapter_wattage_w == 65.0
    assert battery.firmware_version == "0000-0000-0000-0000"
    assert battery.provenance["firmware_version"] == "Lenovo_Battery.FirmwareVersion"
    assert battery.manufacture_date == "04/05/2025"
    assert battery.first_use_date == "03/13/2012"
    assert battery.charge_completion_time == "32 minutes"
    assert battery.remaining_time is None
    assert battery.provenance["remaining_percentage"] == "Lenovo_Battery.RemainingPercentage"
    assert battery.provenance["temperature_c"] == "Lenovo_Battery.Temperature"

    health = analyze_health(battery)
    assert round(health.capacity_health_pct, 2) == 57.41
    assert health.lenovo_health == "Green"
    assert health.reported_charge_pct == 43
    implied = battery.remaining_capacity_wh / battery.full_charge_capacity_wh * 100
    assert abs(health.implied_charge_pct - implied) < 0.05
    assert health.percent_inconsistent is False
