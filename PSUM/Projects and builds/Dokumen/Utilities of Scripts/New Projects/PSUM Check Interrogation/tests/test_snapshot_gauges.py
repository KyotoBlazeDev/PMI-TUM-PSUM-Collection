import unittest

from psum.gui.snapshot_gauges import gauge_values


class SnapshotGaugeTests(unittest.TestCase):
    def test_localized_wmi_units_and_missing_values(self) -> None:
        gauges = gauge_values({
            "RemainingPercentage": "39%",
            "FullChargeCapacity": "35,98Wh",
            "DesignCapacity": "45,73Wh",
            "Voltage": "12,34V",
            "Temperature": "30℃",
        })
        self.assertEqual(gauges[0][1], "39%")
        self.assertEqual(gauges[1][1], "78.7%")
        self.assertEqual(gauges[2][1], "12.34 V")
        self.assertEqual(gauges[3][1], "30 C")
        self.assertEqual(gauge_values({})[0][1], "--")


if __name__ == "__main__":
    unittest.main()
