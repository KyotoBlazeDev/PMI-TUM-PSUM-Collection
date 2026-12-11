from psum.analysis.reliability import classify_score, score_reliability
from psum.models.battery import BatteryData, example_battery


def test_classify_score_bands():
    assert classify_score(95) == "Excellent"
    assert classify_score(80) == "Good"
    assert classify_score(60) == "Fair"
    assert classify_score(40) == "Poor"
    assert classify_score(10) == "Critical"


def test_example_source_is_penalized():
    report = score_reliability(example_battery())
    assert any("example source" in item for item in report.deductions)
    assert report.score < 100


def test_inconsistent_percent_penalized():
    battery = BatteryData(
        adapter=None,
        battery_id=0,
        manufacturer="SANYO",
        fru_part_number=None,
        design_capacity_wh=39.96,
        full_charge_capacity_wh=22.94,
        remaining_capacity_wh=11.26,
        remaining_percentage=100,
        cycle_count=331,
        voltage=11.21,
        wattage=0.0,
        temperature_c=27.0,
        status="NoActivity",
        condition=None,
        battery_health="Green",
        firmware_version=None,
        device_chemistry="Li-Ion",
        source="Lenovo WMI",
        primary_source="Lenovo WMI",
        lenovo_health="Green",
    )
    report = score_reliability(battery)
    assert any("disagree" in item for item in report.deductions)
