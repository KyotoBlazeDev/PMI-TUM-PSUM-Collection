import sqlite3
from contextlib import closing
from uuid import uuid4
import unittest
from pathlib import Path

from psum.analysis.thresholds import ChargeThresholds
from psum.logging.check_settings import CheckSettings


class CheckSettingsTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(__file__).parent / ("check-settings-" + uuid4().hex)
        self.directory.mkdir()
        self.path = self.directory / "psum.sqlite3"
        self.store = CheckSettings(self.path)

    def tearDown(self):
        for item in self.directory.iterdir():
            item.unlink()
        self.directory.rmdir()

    def test_read_does_not_create_database(self):
        self.assertEqual(self.store.load_thresholds(), ChargeThresholds())
        self.assertFalse(self.path.exists())

    def test_round_trip_exact_check_keys(self):
        self.store.save_thresholds(ChargeThresholds(45, 70))
        self.assertEqual(CheckSettings(self.path).load_thresholds(), ChargeThresholds(45, 70))
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.assertEqual(dict(conn.execute("SELECT key,value FROM app_settings")),
                             {"threshold_start": "45", "threshold_stop": "70"})

    def test_preserves_existing_records_and_settings(self):
        self.store.save_thresholds(ChargeThresholds())
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("CREATE TABLE checkins (evidence_id TEXT, note TEXT)")
            conn.execute("INSERT INTO checkins VALUES ('stable-id','Keep this')")
            conn.execute("INSERT INTO app_settings VALUES ('launch_reminders','1')")
            conn.execute("UPDATE app_settings SET value='35' WHERE key='threshold_start'")
            conn.execute("UPDATE app_settings SET value='85' WHERE key='threshold_stop'")
        self.assertEqual(self.store.load_thresholds(), ChargeThresholds(35, 85))
        self.store.save_thresholds(ChargeThresholds(45, 70))
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.assertEqual(conn.execute("SELECT * FROM checkins").fetchall(), [('stable-id', 'Keep this')])
            self.assertEqual(conn.execute("SELECT value FROM app_settings WHERE key='launch_reminders'").fetchone(), ('1',))

    def test_invalid_shared_settings_use_defaults(self):
        self.store.save_thresholds(ChargeThresholds())
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE app_settings SET value='garbage' WHERE key='threshold_start'")
        self.assertEqual(self.store.load_thresholds(), ChargeThresholds())

    def test_read_does_not_migrate_existing_database(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("CREATE TABLE checkins (id INTEGER)")
        self.assertEqual(self.store.load_thresholds(), ChargeThresholds())
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.assertEqual(conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(), [('checkins',)])


