import unittest
from datetime import datetime, timedelta, timezone

from psum.battery.lenovo_snapshot import LenovoBatterySnapshot
from psum.gui.snapshot_trends import significant_snapshot_changes


class SnapshotChangeTests(unittest.TestCase):
    def test_flags_only_latest_meaningful_change_for_same_battery(self):
        day = datetime(2026, 9, 1, tzinfo=timezone.utc)
        old = LenovoBatterySnapshot(1, "a", day, {
            "BarCode": "ABC", "FullChargeCapacity": "80Wh",
            "DesignCapacity": "100Wh", "CycleCount": 100,
        })
        latest = LenovoBatterySnapshot(2, "b", day + timedelta(days=1), {
            "BarCode": "abc", "FullChargeCapacity": "74Wh",
            "DesignCapacity": "100Wh", "CycleCount": 151,
        })
        other = LenovoBatterySnapshot(3, "c", day + timedelta(days=1), {
            "BarCode": "OTHER", "FullChargeCapacity": "40Wh",
            "DesignCapacity": "100Wh", "CycleCount": 200,
        })
        self.assertEqual(significant_snapshot_changes([other, latest, old]), {
            2: ("capacity ratio -6.0 points", "cycle count +51")
        })

    def test_skips_missing_and_small_deltas(self):
        day = datetime(2026, 9, 1, tzinfo=timezone.utc)
        first = LenovoBatterySnapshot(1, "a", day, {
            "BatteryID": "A", "FullChargeCapacity": 80, "DesignCapacity": 100,
        })
        second = LenovoBatterySnapshot(2, "b", day + timedelta(days=1), {
            "BatteryID": "A", "FullChargeCapacity": 77, "DesignCapacity": 100,
            "CycleCount": 300,
        })
        self.assertEqual(significant_snapshot_changes([first, second]), {})


if __name__ == "__main__":
    unittest.main()
