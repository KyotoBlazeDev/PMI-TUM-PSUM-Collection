from psum.collector.windows_wmi import (
    WindowsLiveStatus,
    _live_from_rows,
    apply_live_to_packs,
    apply_windows_live,
    collect_windows_live_statuses,
)
from unittest.mock import patch
from psum.models.battery import example_battery
from psum.analysis.power_status import summarize_power
from psum.ui.icons import choose_battery_icon


def test_live_status_overrides_gauge_and_charge():
    battery = example_battery()
    live = WindowsLiveStatus(
        charging=False,
        discharging=True,
        power_online=False,
        remaining_pct=12,
        wattage=-8.0,
        status_text="Discharging",
    )
    apply_windows_live(battery, live)
    assert battery.remaining_percentage == 12
    assert battery.status == "Discharging"
    assert battery.provenance["status"] == "BatteryStatus.Discharging"
    meter = summarize_power(battery)
    assert "10%" in choose_battery_icon(battery, meter).name


def test_charging_icon_until_almost_full():
    battery = example_battery()
    live = WindowsLiveStatus(charging=True, remaining_pct=80, status_text="Charging")
    apply_windows_live(battery, live)
    name = choose_battery_icon(battery, summarize_power(battery)).name
    assert "Charging" in name


def test_live_overlay_matches_pack_id_not_row_order():
    pack_a = example_battery()
    pack_a.battery_id = 0
    pack_a.remaining_percentage = 70
    pack_b = example_battery()
    pack_b.battery_id = 1
    pack_b.remaining_percentage = 40
    lives = [
        WindowsLiveStatus(
            remaining_pct=33,
            status_text="Discharging",
            tag=r"ACPI\PNP0C0A\1",
            battery_id=1,
        ),
        WindowsLiveStatus(
            remaining_pct=66,
            status_text="Discharging",
            tag=r"ACPI\PNP0C0A\0",
            battery_id=0,
        ),
    ]
    apply_live_to_packs([pack_a, pack_b], lives)
    assert pack_a.remaining_percentage == 66
    assert pack_b.remaining_percentage == 33


def test_missing_pack_does_not_receive_other_packs_live_reading():
    pack_a = example_battery()
    pack_a.battery_id = 0
    pack_a.remaining_percentage = 70
    pack_b = example_battery()
    pack_b.battery_id = 1
    pack_b.remaining_percentage = 40
    lives = [WindowsLiveStatus(
        remaining_pct=33, charging=False, discharging=True,
        power_online=False, battery_id=1,
    )]
    apply_live_to_packs([pack_a, pack_b], lives)
    assert pack_a.remaining_percentage is None
    assert pack_a.charging is None
    assert pack_a.status == "Unknown"
    assert pack_b.remaining_percentage == 33
    assert pack_b.discharging is True


def test_unlabelled_multi_pack_live_row_is_not_assigned_by_order():
    packs = [example_battery(), example_battery()]
    packs[0].battery_id = 0
    packs[1].battery_id = 1
    apply_live_to_packs(packs, [WindowsLiveStatus(remaining_pct=88)])
    assert all(pack.remaining_percentage is None for pack in packs)


def test_conflicting_single_pack_id_is_not_overlaid():
    pack = example_battery()
    pack.battery_id = 0
    apply_live_to_packs([pack], [WindowsLiveStatus(battery_id=1, remaining_pct=88)])
    assert pack.remaining_percentage is None


def test_unlabelled_single_pack_can_receive_single_live_row():
    pack = example_battery()
    pack.battery_id = 0
    apply_live_to_packs([pack], [WindowsLiveStatus(remaining_pct=88)])
    assert pack.remaining_percentage == 88


def test_merged_lenovo_pack_uses_windows_tag_for_live_updates():
    pack = example_battery()
    pack.battery_id = 1
    pack.windows_battery_id = 2
    apply_live_to_packs([pack], [WindowsLiveStatus(battery_id=2, remaining_pct=39)])
    assert pack.battery_id == 1
    assert pack.remaining_percentage == 39


def test_live_status_preserves_win32_status_provenance():
    battery = example_battery()
    live = WindowsLiveStatus(
        status_text="OK",
        status_source="Win32_Battery.Status",
    )
    apply_windows_live(battery, live)
    assert battery.status == "OK"
    assert battery.provenance["status"] == "Win32_Battery.Status"


def test_live_reading_without_gauge_clears_previous_percentage():
    battery = example_battery()
    battery.remaining_percentage = 100
    battery.provenance["remaining_percentage"] = "Win32_Battery.EstimatedChargeRemaining"
    apply_windows_live(battery, WindowsLiveStatus(
        battery_id=0, remaining_pct=None, remaining_wh=9.75,
    ))
    assert battery.remaining_percentage is None
    assert battery.remaining_capacity_wh == 9.75
    assert "remaining_percentage" not in battery.provenance


def test_partial_live_reading_clears_stale_measurements():
    battery = example_battery()
    apply_windows_live(battery, WindowsLiveStatus(
        voltage=12.5, wattage=-8.0, remaining_wh=20.0,
        status_text="Discharging", discharging=True,
    ))
    apply_windows_live(battery, WindowsLiveStatus(
        status_text="Charging", charging=True, discharging=False,
    ))
    assert battery.status == "Charging"
    assert battery.voltage is None
    assert battery.wattage is None
    assert battery.remaining_capacity_wh is None
    assert all(field not in battery.provenance for field in (
        "voltage", "wattage", "remaining_capacity_wh",
    ))


def test_empty_live_result_clears_single_pack_measurements():
    battery = example_battery()
    apply_windows_live(battery, WindowsLiveStatus(
        remaining_pct=50, voltage=12.0, wattage=-5.0,
        status_text="Discharging", discharging=True,
    ))
    apply_live_to_packs([battery], [])
    assert battery.remaining_percentage is None
    assert battery.voltage is None
    assert battery.wattage is None
    assert battery.status == "Unknown"


def test_live_single_pack_joins_win32_gauge_to_wmi_energy():
    raw = {
        "BatteryStatus": [{
            "InstanceName": r"ACPI\PNP0C0A\0_0", "Tag": 2,
            "RemainingCapacity": 10960, "Discharging": True,
        }],
        "Win32_Battery": [{
            "DeviceID": "3415CelxpertLNV-5B10W13897",
            "EstimatedChargeRemaining": 29,
        }],
    }
    with patch("psum.collector.windows_wmi.collect_windows_live_raw_all", return_value=raw):
        lives = collect_windows_live_statuses()
    assert len(lives) == 1
    assert lives[0].remaining_pct == 29
    assert lives[0].remaining_wh == 10.96


def test_live_status_reads_discharge_rate_as_negative_watts():
    live = _live_from_rows(
        {"Discharging": True, "ChargeRate": 0, "DischargeRate": 7650},
        {"Status": "OK"},
    )
    assert live.wattage == -7.65
    assert live.wattage_source == "BatteryStatus.DischargeRate"
