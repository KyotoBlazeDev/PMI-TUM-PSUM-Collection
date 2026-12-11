import unittest
from datetime import datetime, timedelta, timezone

from psum.battery.lenovo_snapshot import LenovoBatterySnapshot
from psum.gui.snapshot_trends import trend_points


class SnapshotTrendTests(unittest.TestCase):
    def test_filters_selected_battery_and_keeps_missing_values(self) -> None:
        day = datetime(2026, 9, 24, tzinfo=timezone.utc)
        first = LenovoBatterySnapshot(1, "a", day, {
            "BarCode": "C6KS1C10016", "FullChargeCapacity": "35,98Wh",
            "DesignCapacity": "45,73Wh", "CycleCount": 431,
        })
        other = LenovoBatterySnapshot(2, "b", day + timedelta(days=1), {
            "BarCode": "OTHER", "FullChargeCapacity": "20Wh",
            "DesignCapacity": "40Wh", "CycleCount": 50,
        })
        last = LenovoBatterySnapshot(3, "c", day + timedelta(days=2), {
            "BarCode": "c6ks1c10016", "CycleCount": 432,
        })
        points = trend_points([last, other, first], last)
        self.assertEqual(len(points), 2)
        self.assertAlmostEqual(points[0][1], 78.68, places=1)
        self.assertEqual(points[0][2], 431)
        self.assertIsNone(points[1][1])
        self.assertEqual(points[1][2], 432)


if __name__ == "__main__":
    unittest.main()
