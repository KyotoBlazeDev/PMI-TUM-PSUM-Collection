from psum.analysis.health import (
    analyze_health,
    calculate_capacity_wear,
    calculate_health,
    classify_health,
    cycle_life_used,
)
from psum.analysis.reliability import estimate_cycle_wear
from psum.models.battery import BatteryData


def _battery(**overrides) -> BatteryData:
    base = dict(
        adapter=None,
        battery_id=0,
        manufacturer="SANYO",
        fru_part_number="LNV-01AV448",
        design_capacity_wh=39.96,
        full_charge_capacity_wh=22.94,
        remaining_capacity_wh=11.26,
        remaining_percentage=100,
        cycle_count=331,
        voltage=11.21,
        wattage=0.0,
        temperature_c=None,
        status="NoActivity",
        condition=None,
        battery_health="Green",
        firmware_version=None,
        device_chemistry="Li-Ion",
        source="Lenovo WMI + Windows WMI",
        primary_source="Lenovo WMI",
        fallback_used=True,
        lenovo_health="Green",
    )
    base.update(overrides)
    return BatteryData(**base)


def test_health_full_capacity():
    assert calculate_health(51.0, 51.0) == 100.0


def test_health_worn_capacity():
    assert calculate_health(40.8, 51.0) == 80.0


def test_live_machine_health():
    assert round(calculate_health(22.94, 39.96), 2) == 57.41


def test_health_missing_values():
    assert calculate_health(None, 51.0) is None
    assert calculate_health(51.0, 0) is None
    assert calculate_health(0, 51.0) is None


def test_classify_health():
    assert classify_health(95) == "GOOD"
    assert classify_health(70) == "DEGRADED"
    assert classify_health(50) == "WORN"


def test_capacity_wear():
    wear = calculate_capacity_wear(22.94, 39.96)
    assert wear is not None
    assert round(wear, 2) == 42.59


def test_cycle_wear():
    assert estimate_cycle_wear(400, 800) == 50.0
    assert estimate_cycle_wear(2000, 800) == 100.0
    assert cycle_life_used(331, 800) == 331 / 800 * 100


def test_lenovo_health_not_mixed_with_capacity():
    report = analyze_health(_battery(remaining_percentage=49))
    assert report.lenovo_health == "Green"
    assert report.capacity_class == "WORN"
    assert round(report.capacity_health_pct, 2) == 57.41


def test_inconsistent_percentage_flagged_not_rewritten():
    report = analyze_health(_battery())
    assert report.reported_charge_pct == 100
    assert report.implied_charge_pct is None
    assert report.capacity_health_pct is None
    assert report.capacity_class == "UNCERTAIN"
    assert report.percent_inconsistent is True


def test_main_charge_warning_describes_conflict_without_replacing_gauge():
    from psum.ui.app import charge_disagreement_text

    battery = _battery(
        remaining_percentage=100,
        remaining_capacity_wh=9.75,
        full_charge_capacity_wh=36.53,
    )
    warning = charge_disagreement_text(battery)
    assert warning is not None
    assert "reported gauge 100%" in warning
    assert "9.75 Wh of 36.53 Wh" in warning
    assert battery.remaining_percentage == 100


def test_replacement_report_suppresses_unreliable_health_across_views():
    from psum.ui.battery_info import detail_lines
    from psum.ui.dialog import format_dialog_text
    from psum.ui.icons import capacity_storage_warning, authorized_service_warning

    battery = _battery(remaining_capacity_wh=25.53, full_charge_capacity_wh=17.26,
                       remaining_percentage=69, cycle_count=339, lenovo_health="Red")
    report = analyze_health(battery)
    assert report.capacity_class == "UNCERTAIN"
    assert report.capacity_health_pct is None
    assert report.capacity_wear_pct is None
    assert report.implied_charge_pct is None
    assert battery.remaining_capacity_wh == 25.53
    assert battery.full_charge_capacity_wh == 17.26
    assert report.reported_charge_pct == 69
    assert report.lenovo_health == "Red"
    assert capacity_storage_warning(battery) is None
    assert authorized_service_warning(battery) is None
    assert "UNCERTAIN" in format_dialog_text(battery, report)
    assert "snapshot" in dict(detail_lines(battery, report))["Warning"]


def test_remaining_above_full_is_uncertain_without_a_gauge():
    report = analyze_health(_battery(remaining_capacity_wh=25.53,
                                    full_charge_capacity_wh=17.26,
                                    remaining_percentage=None))
    assert report.capacity_class == "UNCERTAIN"


def test_health_recovers_when_readings_become_consistent():
    battery = _battery(remaining_capacity_wh=25.53, full_charge_capacity_wh=17.26,
                       remaining_percentage=69)
    assert analyze_health(battery).capacity_class == "UNCERTAIN"
    battery.full_charge_capacity_wh = 37.0
    report = analyze_health(battery)
    assert report.capacity_class == "GOOD"
    assert report.uncertainty_reason is None


def test_nonfinite_capacity_is_unavailable_instead_of_health_classification():
    from psum.analysis.health import implied_charge_percent

    for value in (float("nan"), float("inf"), -float("inf")):
        assert calculate_health(value, 50.0) is None
        assert calculate_health(50.0, value) is None
        assert calculate_capacity_wear(value, 50.0) is None
        assert classify_health(value) is None
        assert implied_charge_percent(value, 50.0) is None
        assert implied_charge_percent(25.0, value) is None
    assert implied_charge_percent(0.0, 50.0) == 0.0
