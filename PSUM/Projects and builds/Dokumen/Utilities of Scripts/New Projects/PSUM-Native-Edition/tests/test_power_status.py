from psum.analysis.power_status import classify_source, classify_state, summarize_power
from psum.models.battery import BatteryData
from psum.ui.app import total_remaining_pct


def _pack(**kwargs) -> BatteryData:
    base = dict(
        adapter=None,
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


def test_charging_on_ac():
    meter = summarize_power(_pack(adapter="65W AC", status="Charging"))
    assert meter.source == "AC power"
    assert meter.state == "Charging"


def test_explicit_charging_wins_at_full_gauge():
    meter = summarize_power(_pack(remaining_percentage=100, status="Charging", wattage=1.0))
    assert meter.state == "Charging"


def test_discharging_on_battery():
    assert classify_source(_pack(adapter=None, status="Discharging", wattage=-8.0)) == "Battery"
    assert classify_state(_pack(status="Discharging")) == "Discharging"


def test_full_when_100_and_idle():
    assert classify_state(_pack(remaining_percentage=100, status="NoActivity", wattage=0.0)) == "Full"


def test_known_live_flags_report_idle_without_ac_evidence():
    battery = _pack(
        adapter=None, remaining_percentage=70, status="NoActivity", wattage=0.0,
        charging=False, discharging=False, power_online=False,
    )
    assert classify_state(battery) == "Idle"


def test_live_ac_idle_below_full_remains_idle_and_explains_possible_causes():
    battery = _pack(
        adapter="AC power", remaining_percentage=70, status="NoActivity", wattage=0.0,
        charging=False, discharging=False, power_online=True,
    )
    meter = summarize_power(battery)
    assert meter.state == "Idle"
    assert meter.warnings == (
        "AC connected; battery is not charging. Charge thresholds, conservation "
        "settings, or firmware policy may be responsible.",
    )


def test_windows_ok_on_ac_with_known_idle_flags_is_idle():
    battery = _pack(
        adapter="AC power", remaining_percentage=77, status="OK", wattage=-0.0,
        charging=False, discharging=False, power_online=True,
    )
    meter = summarize_power(battery)
    assert meter.source == "AC power"
    assert meter.state == "Idle"
    assert meter.warnings


def test_windows_ok_without_live_flags_is_unavailable():
    battery = _pack(adapter="65W compatible adapter", status="OK", wattage=0.0)
    assert classify_state(battery) == "Charging state unavailable"


def test_not_charging_does_not_match_active_charging():
    assert classify_state(_pack(adapter="AC power", status="Not Charging", wattage=0.0)) == "Charging state unavailable"


def test_verified_exact_lenovo_thermal_pause_is_qualified_as_cached():
    battery = _pack(
        adapter="AC power",
        remaining_percentage=70,
        status="OK",
        wattage=0.0,
        temperature_c=47.0,
        charging=False,
        discharging=False,
        power_online=True,
        temperature_from_windows=True,
        lenovo_status="Charging paused / thermal protection",
        lenovo_identity_verified=True,
    )
    meter = summarize_power(battery)
    assert meter.state == "Charging paused / thermal protection (Lenovo cached report)"
    assert "cached report" in meter.warnings[0]
    assert "Temperature alone does not confirm thermal protection" in meter.warnings[1]


def test_temperature_alone_does_not_claim_thermal_protection():
    meter = summarize_power(_pack(
        status="Idle", adapter=None, wattage=0.0, temperature_c=47.0,
        charging=False, discharging=False, power_online=False,
        temperature_from_windows=True,
    ))
    assert meter.state == "Idle"
    assert "Temperature alone does not confirm thermal protection" in meter.warnings[0]


def test_unverified_or_fuzzy_lenovo_text_cannot_supply_pause_reason():
    battery = _pack(
        charging=False, discharging=False, power_online=True, wattage=0.0,
        lenovo_status="Not charging because thermal protection is not active",
        lenovo_identity_verified=True,
    )
    meter = summarize_power(battery)
    assert meter.state == "Idle"
    assert "thermal protection" not in meter.warnings[0]


def test_stale_lenovo_snapshot_cannot_supply_pause_reason():
    battery = _pack(
        charging=False, discharging=False, power_online=True, wattage=0.0,
        lenovo_status="Charging paused / conservation mode",
        lenovo_identity_verified=True,
        stale_lenovo_snapshot=True,
    )
    assert summarize_power(battery).state == "Idle"


def test_negative_watts_counts_as_discharging():
    assert classify_state(_pack(status="Charging", wattage=-7.5, remaining_percentage=55)) == "Discharging"


def test_total_remaining_uses_energy_not_average_percent():
    first = _pack(remaining_capacity_wh=16.0, full_charge_capacity_wh=20.0, remaining_percentage=80)
    second = _pack(remaining_capacity_wh=10.0, full_charge_capacity_wh=20.0, remaining_percentage=50)
    assert total_remaining_pct([first, second]) == 65
