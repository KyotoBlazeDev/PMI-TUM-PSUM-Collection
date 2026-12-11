import unittest
from datetime import datetime, timedelta, timezone

from psum.checkin.model import BatteryLifecycle, StoredBatteryInspection
from psum.checkin.reminders import stored_reminders


class ReminderTests(unittest.TestCase):
    def test_only_stored_due_and_upcoming(self):
        now = datetime(2026, 10, 1, tzinfo=timezone.utc)
        old = StoredBatteryInspection("old", now - timedelta(days=125), True,
                                      False, False, False, False, True, True, 50, 11.1)
        recent = StoredBatteryInspection("recent", now - timedelta(days=2), True,
                                         False, False, False, False, True, True, 50, 11.1)
        items = stored_reminders([
            ("old", BatteryLifecycle.STORED, old),
            ("new", BatteryLifecycle.STORED, None),
            ("recent", BatteryLifecycle.STORED, recent),
            ("installed", BatteryLifecycle.INSTALLED, None),
        ], now)
        self.assertEqual({item.profile_id: item.status for item in items},
                         {"old": "Overdue", "new": "Due now"})

    def test_due_today_is_not_overdue(self):
        now = datetime(2026, 10, 1, tzinfo=timezone.utc)
        checked = StoredBatteryInspection("battery", datetime(2026, 6, 1, tzinfo=timezone.utc),
                                           True, False, False, False, False, True, True, 50, 11.1)
        items = stored_reminders([("battery", BatteryLifecycle.STORED, checked)], now)
        self.assertEqual(items[0].status, "Due today")


if __name__ == "__main__":
    unittest.main()
