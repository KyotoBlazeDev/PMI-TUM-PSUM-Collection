import tempfile
import sqlite3
from contextlib import closing
import unittest
from pathlib import Path

from psum.checkin.database_backup import backup_database, restore_database
from psum.checkin.storage import CheckInStorage


class DatabaseBackupTests(unittest.TestCase):
    def test_backup_and_restore_round_trip(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            active = Path(directory) / "active.sqlite3"
            backup = Path(directory) / "backup #1.sqlite3"
            storage = CheckInStorage(active)
            storage.set_setting("example", "original")
            backup_database(active, backup)
            storage.set_setting("example", "changed")
            safety = restore_database(active, backup)
            self.assertEqual(CheckInStorage(active).get_setting("example"), "original")
            self.assertEqual(CheckInStorage(safety).get_setting("example"), "changed")

    def test_invalid_backup_does_not_replace_active(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            active = Path(directory) / "active.sqlite3"
            invalid = Path(directory) / "invalid.sqlite3"
            CheckInStorage(active).set_setting("example", "retained")
            invalid.write_text("not sqlite")
            with self.assertRaises(Exception):
                restore_database(active, invalid)
            self.assertEqual(CheckInStorage(active).get_setting("example"), "retained")

    def test_missing_required_column_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            active = Path(directory) / "active.sqlite3"
            malformed = Path(directory) / "malformed.sqlite3"
            CheckInStorage(active).set_setting("example", "retained")
            with closing(sqlite3.connect(malformed)) as connection:
                with connection:
                    for table in ("checkins", "battery_profile_state",
                                  "stored_battery_inspections", "lenovo_battery_snapshots"):
                        connection.execute(f"CREATE TABLE {table} (id INTEGER)")
            with self.assertRaisesRegex(ValueError, "incompatible"):
                restore_database(active, malformed)
            self.assertEqual(CheckInStorage(active).get_setting("example"), "retained")
