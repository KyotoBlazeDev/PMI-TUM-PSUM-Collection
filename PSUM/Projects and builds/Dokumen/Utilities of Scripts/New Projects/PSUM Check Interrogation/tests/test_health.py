import unittest

from psum.battery.health import calculate_health
from psum.battery.telemetry import BatteryTelemetry


class HealthTests(unittest.TestCase):
    def test_disagreement_withholds_health_and_wear(self):
        for remaining, charge in ((41000, 100), (20000, 65), (0, 15)):
            with self.subTest(remaining=remaining):
                health = calculate_health(BatteryTelemetry(
                    design_capacity_mwh=50000, full_charge_capacity_mwh=40000,
                    remaining_capacity_mwh=remaining, charge_percent=charge))
                self.assertEqual(health.label, "Uncertain")
                self.assertIsNone(health.percent)
                self.assertIsNone(health.wear_percent)
                self.assertTrue(health.uncertainty_reason)

    def test_agreement_and_missing_gauge_preserve_health(self):
        for charge in (50, 64, None):
            health = calculate_health(BatteryTelemetry(
                design_capacity_mwh=50000, full_charge_capacity_mwh=40000,
                remaining_capacity_mwh=20000, charge_percent=charge))
            self.assertEqual(health.percent, 80)

    def test_calculates_capacity_ratio(self) -> None:
        health = calculate_health(BatteryTelemetry(design_capacity_mwh=50000, full_charge_capacity_mwh=40000))
        self.assertEqual(health.percent, 80.0)
        self.assertEqual(health.wear_percent, 20.0)

    def test_unknown_without_design_capacity(self) -> None:
        self.assertIsNone(calculate_health(BatteryTelemetry(full_charge_capacity_mwh=40000)).percent)

    def test_critical_below_30_percent(self) -> None:
        for capacity, label in ((28400, "Critical"), (29900, "Critical"), (30000, "Poor"), (79900, "Service recommended"), (80000, "Good")):
            with self.subTest(capacity=capacity):
                health = calculate_health(BatteryTelemetry(
                    design_capacity_mwh=100000, full_charge_capacity_mwh=capacity
                ))
                self.assertEqual(health.label, label)
