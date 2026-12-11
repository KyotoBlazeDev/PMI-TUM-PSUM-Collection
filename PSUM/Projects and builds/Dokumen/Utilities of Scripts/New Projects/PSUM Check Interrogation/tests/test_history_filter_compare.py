import unittest
from datetime import datetime, timezone

from psum.checkin.history_filter import in_date_range, parse_date_range
from psum.checkin.model import StoredBatteryInspection
from psum.gui.stored_battery_history import inspection_comparison_rows


class HistoryFilterCompareTests(unittest.TestCase):
    def test_inclusive_dates_and_invalid_range(self):
        first, last = parse_date_range("2026-09-01", "2026-09-30")
        self.assertTrue(in_date_range(datetime(2026, 9, 30, 12, tzinfo=timezone.utc),
                                      first, last))
        self.assertFalse(in_date_range(datetime(2026, 10, 1, tzinfo=timezone.utc),
                                       first, last))
        with self.assertRaises(ValueError):
            parse_date_range("2026-10-01", "2026-09-30")

    def test_inspection_comparison_preserves_missing_answers(self):
        when = datetime(2026, 9, 1, tzinfo=timezone.utc)
        earlier = StoredBatteryInspection("A", when, False, None, None, None, None,
                                           False, False)
        later = StoredBatteryInspection("A", when, True, False, False, False, False,
                                         True, True, 50, 11.1)
        rows = dict((name, (left, right))
                    for name, left, right in inspection_comparison_rows(earlier, later))
        self.assertEqual(rows["Swelling/deformation"], ("Not checked", "No"))
        self.assertEqual(rows["Charge"], ("Not checked", "50%"))


if __name__ == "__main__":
    unittest.main()
