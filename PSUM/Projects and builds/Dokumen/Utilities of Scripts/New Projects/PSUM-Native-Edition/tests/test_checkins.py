import hashlib
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from uuid import UUID, uuid4

from psum.logging.checkins import CheckInStore, battery_identity, identity_description
from psum.models.battery import unavailable_battery


class CheckInTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(__file__).parent / ('checkins-' + uuid4().hex)
        self.directory.mkdir()
        self.store = CheckInStore(self.directory / 'shared.sqlite3')
        self.battery = unavailable_battery()
        self.battery.raw_windows = {'Win32_Battery': {'Name': 'Battery', 'DeviceID': 'Device A'},
                                    'BatteryStaticData': {'ManufactureName': 'SANYO'}}
        self.battery.remaining_percentage = 74
        self.battery.charging = True
        self.battery.power_online = True

    def tearDown(self):
        for item in self.directory.iterdir():
            item.unlink()
        self.directory.rmdir()

    def test_check_identity_and_round_trip(self):
        identity = hashlib.sha256(b'SANYO|Battery|Device A').hexdigest()[:16]
        self.assertEqual(battery_identity(self.battery), identity)
        evidence = self.store.save(self.battery, ' Native note ')
        UUID(evidence)
        row = CheckInStore(self.store.path).history(identity)[0]
        self.assertEqual((row['battery_id'], row['state'], row['note'], row['evidence_id']),
                         (identity, 'Charging', 'Native note', evidence))
        self.assertEqual(self.store.history('other-pack'), [])

    def test_read_does_not_create_file(self):
        self.assertEqual(self.store.history(), [])
        self.assertFalse(self.store.path.exists())

    def test_unknown_identity_is_not_saved(self):
        self.battery.raw_windows = {}
        with self.assertRaises(ValueError):
            self.store.save(self.battery, '')
        self.assertFalse(self.store.path.exists())

    def test_note_validation(self):
        with self.assertRaises(ValueError):
            self.store.save(self.battery, 'x' * 501)

    def test_missing_manufacturer_can_split_same_windows_device(self):
        previous = battery_identity(self.battery)
        self.battery.raw_windows['BatteryStaticData'] = {}
        self.assertNotEqual(previous, battery_identity(self.battery))
        self.assertIn('unavailable', identity_description(self.battery))

    def test_description_uses_windows_manufacturer_not_cached_lenovo(self):
        self.battery.manufacturer = 'Celxpert'
        self.assertEqual(identity_description(self.battery), 'Current Windows manufacturer: SANYO.')

    def test_legacy_migration_preserves_records_and_assigns_stable_ids(self):
        with closing(sqlite3.connect(self.store.path)) as conn, conn:
            conn.execute("CREATE TABLE checkins (id INTEGER PRIMARY KEY AUTOINCREMENT, recorded_at TEXT NOT NULL, battery_id TEXT NOT NULL, charge_percent INTEGER, state TEXT NOT NULL, health_percent REAL, cycle_count INTEGER, note TEXT NOT NULL DEFAULT '')")
            conn.execute("INSERT INTO checkins(recorded_at,battery_id,state,note) VALUES ('2026-10-01','other-pack','Unknown','legacy')")
            conn.execute("CREATE TABLE app_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            conn.execute("INSERT INTO app_settings VALUES ('threshold_start','45')")
        self.store.save(self.battery, 'new')
        legacy = self.store.history('other-pack')[0]
        UUID(legacy['evidence_id'])
        self.store.save(self.battery, 'another')
        self.assertEqual(self.store.history('other-pack')[0]['evidence_id'], legacy['evidence_id'])
        self.assertEqual(legacy['note'], 'legacy')
        with closing(sqlite3.connect(self.store.path)) as conn:
            self.assertEqual(conn.execute('SELECT value FROM app_settings').fetchone(), ('45',))
