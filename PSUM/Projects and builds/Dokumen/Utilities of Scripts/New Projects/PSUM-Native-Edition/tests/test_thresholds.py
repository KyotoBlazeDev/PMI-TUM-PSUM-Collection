import unittest

from psum.analysis.thresholds import ChargeThresholds, diagnose_thresholds
from psum.models.battery import unavailable_battery


class ThresholdComparisonTests(unittest.TestCase):
    def setUp(self):
        self.battery = unavailable_battery()
        self.battery.remaining_percentage = 74
        self.battery.power_online = True
        self.battery.charging = True
        self.battery.discharging = False
        self.thresholds = ChargeThresholds(45, 70)

    def test_charging_above_entered_stop_does_not_claim_active_setting(self):
        result = diagnose_thresholds(self.battery, self.thresholds)
        self.assertIn("at or above", result)
        self.assertIn("Actual settings are unverified", result)

    def test_unknown_charging_never_reports_no_conflict(self):
        self.battery.charging = None
        self.assertIn("unavailable", diagnose_thresholds(self.battery, self.thresholds))

    def test_unknown_ac_does_not_use_cached_adapter_description(self):
        self.battery.power_online = None
        self.battery.adapter = "65 W Adapter"
        self.assertIn("unavailable", diagnose_thresholds(self.battery, self.thresholds))

    def test_conflicting_flags(self):
        self.battery.discharging = True
        self.assertIn("flags conflict", diagnose_thresholds(self.battery, self.thresholds))

    def test_battery_power(self):
        self.battery.power_online = False
        self.assertIn("cannot be compared", diagnose_thresholds(self.battery, self.thresholds))

    def test_not_charging_below_start(self):
        self.battery.remaining_percentage = 40
        self.battery.charging = False
        self.assertIn("Not charging", diagnose_thresholds(self.battery, self.thresholds))

    def test_validation(self):
        for start, stop in ((70, 45), (50, 50), (-1, 80), (40, 101), (40.5, 80), (True, 80)):
            with self.assertRaises(ValueError):
                ChargeThresholds(start, stop)

    def test_no_battery(self):
        self.assertIn("unavailable", diagnose_thresholds(None, self.thresholds))
