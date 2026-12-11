import unittest

from psum.battery.telemetry import BatteryTelemetry
from psum.battery.thresholds import ChargeThresholds, diagnose_thresholds


class ThresholdTests(unittest.TestCase):
    def test_rejects_overlapping_thresholds(self) -> None:
        with self.assertRaises(ValueError):
            ChargeThresholds(80, 80)

    def test_warns_if_charging_above_stop(self) -> None:
        telemetry = BatteryTelemetry(charge_percent=85, ac_connected=True, charging=True)
        result = diagnose_thresholds(telemetry, ChargeThresholds(40, 80))
        self.assertEqual(result.level, "warning")
        self.assertIn("unverified", result.message)

    def test_does_not_diagnose_while_discharging(self) -> None:
        telemetry = BatteryTelemetry(charge_percent=20, ac_connected=False, charging=False)
        result = diagnose_thresholds(telemetry, ChargeThresholds())
        self.assertEqual(result.level, "unknown")

    def test_matching_observation_does_not_confirm_active_settings(self) -> None:
        telemetry = BatteryTelemetry(charge_percent=68, ac_connected=True, charging=True)
        result = diagnose_thresholds(telemetry, ChargeThresholds(40, 80))
        self.assertEqual(result.level, "ok")
        self.assertIn("entered values", result.message)
        self.assertIn("unverified", result.message)
