import unittest

from psum.gui.snapshot_chassis import chassis_values


class SnapshotChassisTests(unittest.TestCase):
    def test_preserves_reported_values_and_marks_missing_fields(self) -> None:
        fields = dict(chassis_values({
            "Adapter": "65W AC", "Status": "NoActivity", "Condition": "Normal",
            "Voltage": "12,34V", "Temperature": "30℃", "Wattage": "0W",
        }))
        self.assertEqual(fields["VOLTAGE"], "12,34V")
        self.assertEqual(fields["POWER"], "0W")
        self.assertEqual(dict(chassis_values({"Status": None}))["STATUS"], "Not available")

    def test_saved_health_values_are_distinct(self) -> None:
        fields = dict(chassis_values({
            "BatteryHealth": "Green", "FullChargeCapacity": 45000,
            "DesignCapacity": 50000,
        }))
        self.assertEqual(fields["LENOVO HEALTH"], "Green")
        self.assertEqual(fields["CAPACITY HEALTH"], "90.0%")
        self.assertEqual(dict(chassis_values({}))["CAPACITY HEALTH"], "Not available")


if __name__ == "__main__":
    unittest.main()
