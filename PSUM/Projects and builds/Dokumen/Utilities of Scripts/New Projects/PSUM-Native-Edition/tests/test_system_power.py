from psum.collector.system_power import (
    UNKNOWN_LIFETIME,
    apply_system_power_fallback,
    normalize_system_power_status,
)
from psum.collector.windows_wmi import WindowsLiveStatus, apply_windows_live
from psum.models.battery import unavailable_battery


def test_native_unknown_sentinels_remain_unavailable():
    status = normalize_system_power_status(255, 255, 255, 255, UNKNOWN_LIFETIME)
    assert status.ac_online is None
    assert status.charging is None
    assert status.remaining_pct is None
    assert status.remaining_seconds is None


def test_native_status_fills_missing_battery_fields():
    battery = unavailable_battery()
    status = normalize_system_power_status(0, 2, 47, 1, 7200)
    apply_system_power_fallback(battery, status)
    assert battery.remaining_percentage == 47
    assert battery.status == "Discharging"
    assert battery.remaining_time == "2h 00m"
    assert battery.battery_saver is True
    assert battery.provenance["remaining_percentage"].startswith("GetSystemPowerStatus")


def test_native_status_recovers_partial_wmi_sample_after_resume():
    battery = unavailable_battery()
    battery.adapter = "AC power"
    apply_windows_live(
        battery,
        WindowsLiveStatus(
            remaining_pct=None,
            charging=None,
            discharging=None,
            power_online=None,
            status_text=None,
        ),
    )

    apply_system_power_fallback(
        battery,
        normalize_system_power_status(0, 2, 65, 0, 7320),
    )

    assert battery.remaining_percentage == 65
    assert battery.power_online is False
    assert battery.charging is False
    assert battery.discharging is True
    assert battery.status == "Discharging"
    assert battery.remaining_time == "2h 02m"
