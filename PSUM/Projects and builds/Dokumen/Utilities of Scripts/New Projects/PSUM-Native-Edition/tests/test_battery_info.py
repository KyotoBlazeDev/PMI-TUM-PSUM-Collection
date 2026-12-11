from psum.analysis.health import analyze_health
from psum.collector import merge_battery
from psum.collector.windows_wmi import collect_windows_battery
from psum.models.battery import example_battery, unavailable_battery
from psum.ui.battery_info import alert_levels, battery_unique_id, detail_lines
from psum.ui.report import fmt_capacity


def test_detail_includes_identity_fields():
    battery = example_battery()
    lines = dict(detail_lines(battery, analyze_health(battery)))
    assert lines["Chemistry"]
    assert "Power state" in lines
    assert "Manufacturer" in lines
    assert "Firmware" in lines


def test_detail_exposes_batterymon_comparable_live_fields():
    battery = example_battery()
    battery.fru_part_number = "LNV-01AV448"
    battery.wattage = -9.307
    lines = dict(detail_lines(battery))
    assert lines["Device name / FRU"] == "LNV-01AV448"
    assert lines["Current capacity"].startswith("46.07 Wh")
    assert lines["Charge rate"] == "-9.31 W"
    assert lines["Time remaining"].endswith("(derived)")


def test_alert_levels_use_reported_thresholds_without_reordering():
    battery = example_battery()
    battery.default_alert1_wh = 0.2
    battery.default_alert2_wh = 1.998
    assert alert_levels(battery) == "Warning: 1998 mWh / Low: 200 mWh"
    battery.relative_units = True
    assert alert_levels(battery) == "N/A"


def test_windows_static_alert_levels_are_converted_from_mwh():
    battery = collect_windows_battery({
        "BatteryStaticData": {"Tag": 1, "DefaultAlert1": 200, "DefaultAlert2": 1998},
    })
    assert battery is not None
    assert alert_levels(battery) == "Warning: 1998 mWh / Low: 200 mWh"


def test_windows_alert_levels_survive_lenovo_merge():
    lenovo = example_battery()
    windows = collect_windows_battery({
        "BatteryStaticData": {"Tag": 2, "DefaultAlert1": 200, "DefaultAlert2": 1998},
    })
    merged = merge_battery(lenovo, windows)
    assert merged is not None
    assert alert_levels(merged) == "Warning: 1998 mWh / Low: 200 mWh"


def test_unique_id_combines_serial_manufacturer_and_device_name():
    battery = example_battery()
    battery.serial_number = "54023"
    battery.manufacturer = "SANYO"
    battery.fru_part_number = "LNV-01AV448"
    battery.barcode = "INCOMPLETE-BARCODE"

    assert battery_unique_id(battery, show_ids=True) == "54023SANYOLNV-01AV448"
    assert battery_unique_id(battery, show_ids=False) == "•4023SANYOLNV-01AV448"


def test_unique_id_falls_back_to_barcode_without_serial():
    battery = example_battery()
    battery.serial_number = None
    battery.barcode = "1ZJTD22C81D"

    assert battery_unique_id(battery) == "1ZJTD22C81D"


def test_capacity_shows_derived_mah_using_design_voltage():
    assert fmt_capacity(39.96, 11.1) == "39.96 Wh (3600 mAh, derived)"
    assert fmt_capacity(39.96, None) == "39.96 Wh"


def test_unavailable_battery_contains_no_sample_telemetry():
    battery = unavailable_battery()
    assert battery.source == "Unavailable"
    assert battery.remaining_percentage is None
    assert battery.full_charge_capacity_wh is None
    assert battery.status == "Unknown"


def test_details_show_pack_voltage_without_inferring_cell_count():
    battery = example_battery()
    battery.design_voltage_v = 11.1
    battery.voltage = 12.0
    lines = dict(detail_lines(battery))
    assert lines["Voltage"] == "12.00 V"
    assert lines["Design voltage"] == "11.10 V"
    assert "Cell-group voltage" not in lines
