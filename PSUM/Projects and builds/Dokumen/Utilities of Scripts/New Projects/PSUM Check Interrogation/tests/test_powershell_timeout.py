import subprocess
import unittest
from unittest.mock import patch

from psum.battery.telemetry import WindowsBatteryProvider, _run_powershell


class PowerShellTimeoutTests(unittest.TestCase):
    def test_timed_out_wmi_query_returns_no_optional_data(self) -> None:
        with patch("psum.battery.telemetry.subprocess.run", side_effect=subprocess.TimeoutExpired("powershell", 10)):
            self.assertEqual(_run_powershell("Get-CimInstance BatteryStatus"), "")

    def test_aggregate_status_survives_missing_wmi_data(self) -> None:
        status = {
            "charge_percent": 7, "runtime_min": None, "ac_connected": True,
            "charging": True, "battery_saver": False,
        }
        with patch.object(WindowsBatteryProvider, "_read_system_status", return_value=status), \
             patch("psum.battery.telemetry.read_battery_profiles", return_value=[]):
            telemetry = WindowsBatteryProvider(command_runner=lambda _script: "").read()
        self.assertEqual(telemetry.charge_percent, 7)
        self.assertTrue(telemetry.charging)
        self.assertIsNone(telemetry.full_charge_capacity_mwh)
