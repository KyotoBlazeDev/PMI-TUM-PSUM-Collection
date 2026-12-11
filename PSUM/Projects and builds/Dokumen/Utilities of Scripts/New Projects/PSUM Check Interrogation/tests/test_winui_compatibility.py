import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from psum.checkin.model import BatteryLifecycle
from psum.checkin.storage import CheckInStorage
from psum.gui.main_window import _saved_refresh_label, _saved_thresholds


class WinUICompatibilityTests(unittest.TestCase):
    def test_known_profiles_include_saved_lifecycle_and_inspection(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            path = Path(directory) / "shared.sqlite3"
            storage = CheckInStorage(path)
            storage.set_lifecycle("LIFECYCLE", BatteryLifecycle.STORED)
            with closing(sqlite3.connect(path)) as connection:
                with connection:
                    connection.execute(
                        "INSERT INTO stored_battery_inspections "
                        "(profile_id, checked_at, physically_inspected, charge_measured, voltage_measured) "
                        "VALUES (?, ?, 1, 0, 0)",
                        ("INSPECTION", "2026-01-01T00:00:00+07:00"),
                    )
            self.assertEqual(storage.known_profile_ids(), ("INSPECTION", "LIFECYCLE"))

    def test_shared_settings_accept_winui_values_and_fallback(self):
        self.assertEqual(_saved_refresh_label("120"), "2 min")
        self.assertEqual(_saved_refresh_label("999"), "10 sec")
        self.assertEqual((_saved_thresholds("35", "85").start_percent,
                          _saved_thresholds("35", "85").stop_percent), (35, 85))
        self.assertEqual((_saved_thresholds("85", "35").start_percent,
                          _saved_thresholds("85", "35").stop_percent), (40, 80))
