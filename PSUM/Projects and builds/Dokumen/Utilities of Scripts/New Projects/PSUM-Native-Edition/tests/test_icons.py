from psum.analysis.power_status import summarize_power
from psum.models.battery import BatteryData
from psum.ui.icons import (
    authorized_service_warning,
    capacity_storage_warning,
    choose_battery_icon,
)


def _pack(**kwargs) -> BatteryData:
    base = dict(
        adapter="65W AC",
        battery_id=1,
        manufacturer="SANYO",
        fru_part_number=None,
        design_capacity_wh=39.96,
        full_charge_capacity_wh=20.10,
        remaining_capacity_wh=9.56,
        remaining_percentage=47,
        cycle_count=336,
        voltage=12.4,
        wattage=12.43,
        temperature_c=30.0,
        status="Charging",
        condition="Normal",
        battery_health="Green",
        firmware_version=None,
        device_chemistry="Li-Ion",
    )
    base.update(kwargs)
    return BatteryData(**base)


def test_charging_uses_charging_icon():
    battery = _pack(status="Charging", wattage=12.43)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert path.exists()
    assert "Charging" in path.name


def test_charging_uses_plug_icon_near_full():
    battery = _pack(status="Charging", remaining_percentage=98, wattage=1.0)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert "Charging" in path.name


def test_charging_uses_plug_icon_at_full_gauge():
    battery = _pack(status="Charging", remaining_percentage=100, wattage=1.0)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert "Charging" in path.name


def test_full_charge_uses_standalone_plug_icon():
    battery = _pack(status="Full", remaining_percentage=100, wattage=0.0)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert path.name == "Plug.png"


def test_idle_uses_standalone_plug_icon():
    battery = _pack(status="NoActivity", remaining_percentage=75, wattage=0.0)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert path.name == "Plug.png"


def test_ok_on_ac_uses_standalone_plug_icon():
    battery = _pack(status="OK", remaining_percentage=75, wattage=0.0, adapter="AC power")
    path = choose_battery_icon(battery, summarize_power(battery))
    assert path.name == "Plug.png"


def test_discharging_55_uses_half_not_charging():
    battery = _pack(status="Discharging", remaining_percentage=55, wattage=-6.0, adapter=None)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert path.exists()
    assert "50%" in path.name
    assert "Charging" not in path.name


def test_stale_charging_flag_does_not_win_on_battery():
    battery = _pack(status="Charging", remaining_percentage=55, wattage=-8.0, adapter=None)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert "50%" in path.name
    assert "Charging" not in path.name


def test_critical_threshold_uses_red_cross_error_icon():
    battery = _pack(status="Discharging", remaining_percentage=10, wattage=-6.0, adapter=None)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert path.exists()
    assert "Battery error" in path.name
    assert path.suffix == ".png"


def test_critically_reduced_capacity_uses_error_icon_and_explanation():
    battery = _pack(
        status="Charging",
        remaining_percentage=75,
        full_charge_capacity_wh=17.26,
        remaining_capacity_wh=12.945,
        design_capacity_wh=39.96,
        battery_health="Red",
    )
    path = choose_battery_icon(battery, summarize_power(battery))
    assert "Battery error" in path.name
    assert capacity_storage_warning(battery) == (
        "The battery can only store 43% of its original design capacity."
    )


def test_healthy_capacity_has_no_storage_warning():
    battery = _pack(full_charge_capacity_wh=36, design_capacity_wh=40)
    assert capacity_storage_warning(battery) is None


def test_lenovo_health_classification_overrides_generic_threshold():
    battery = _pack(
        full_charge_capacity_wh=17.26,
        design_capacity_wh=39.96,
        battery_health="Green",
    )
    assert capacity_storage_warning(battery) is None


def test_percentage_threshold_is_fallback_without_lenovo_health():
    battery = _pack(
        full_charge_capacity_wh=17.26,
        design_capacity_wh=39.96,
        battery_health=None,
        condition=None,
    )
    assert capacity_storage_warning(battery) == (
        "The battery can only store 43% of its original design capacity."
    )


def test_critical_capacity_recommends_authorized_service():
    battery = _pack(
        full_charge_capacity_wh=17.26,
        design_capacity_wh=39.96,
        battery_health="Red",
    )
    warning = authorized_service_warning(battery)
    assert warning is not None
    assert "Lenovo-authorized technician" in warning
    assert "household waste" in warning


def test_fair_lenovo_state_uses_capacity_fallback():
    battery = _pack(
        full_charge_capacity_wh=17.26,
        design_capacity_wh=39.96,
        battery_health="Fair",
    )
    assert authorized_service_warning(battery) is not None


def test_noncritical_capacity_has_no_service_dialog():
    battery = _pack(full_charge_capacity_wh=36, design_capacity_wh=40)
    assert authorized_service_warning(battery) is None


def test_above_critical_uses_low_icon():
    battery = _pack(status="Discharging", remaining_percentage=11, wattage=-6.0, adapter=None)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert "10%" in path.name


def test_low_band_reaches_33():
    battery = _pack(status="Discharging", remaining_percentage=33, wattage=-6.0, adapter=None)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert "10%" in path.name


def test_half_band_starts_after_33():
    battery = _pack(status="Discharging", remaining_percentage=34, wattage=-6.0, adapter=None)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert "50%" in path.name


def test_half_band_reaches_66():
    battery = _pack(status="Discharging", remaining_percentage=66, wattage=-6.0, adapter=None)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert path.exists()
    assert "50%" in path.name
    assert path.suffix == ".png"


def test_full_icon_after_66():
    battery = _pack(status="Discharging", remaining_percentage=67, wattage=-6.0, adapter=None)
    path = choose_battery_icon(battery, summarize_power(battery))
    assert "Full" in path.name
