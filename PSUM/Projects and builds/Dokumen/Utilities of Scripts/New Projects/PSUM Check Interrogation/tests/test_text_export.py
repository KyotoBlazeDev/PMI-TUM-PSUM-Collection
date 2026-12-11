import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from psum.checkin.model import BatteryCheckIn, StoredBatteryInspection
from psum.checkin.storage import CheckInStorage
from psum.checkin.text_export import render_checkin_text, render_inspection_text


class TextExportTests(unittest.TestCase):
    def test_new_records_keep_unique_evidence_ids_and_truthful_text(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            storage = CheckInStorage(Path(directory) / "evidence.sqlite3")
            storage.add(BatteryCheckIn(
                datetime(2026, 9, 21, 12, tzinfo=timezone.utc),
                "hashed-battery", 68, "Charging", 81.0, 421, "manual note",
            ))
            storage.add_stored_inspection(StoredBatteryInspection(
                profile_id="OLD", checked_at=datetime(2026, 9, 21, 13, tzinfo=timezone.utc),
                physically_inspected=True, swelling=False, leakage=False,
                unusual_odor=False, unexpected_warmth=False,
                charge_measured=True, voltage_measured=False, charge_percent=45,
            ))
            checkin = storage.recent()[0]
            inspection = storage.stored_inspections("OLD")[0]
            UUID(checkin.evidence_id)
            UUID(inspection.evidence_id)
            self.assertNotEqual(checkin.evidence_id, inspection.evidence_id)
            self.assertIn(checkin.evidence_id, render_checkin_text(checkin))
            self.assertIn("Telemetry acquisition time: Not recorded", render_checkin_text(checkin))
            self.assertIn("Original field sources: Not recorded", render_checkin_text(checkin))
            self.assertIn(inspection.evidence_id, render_inspection_text(inspection))
            self.assertIn("Result (derived): CHECK COMPLETE", render_inspection_text(inspection))
            self.assertIn("Measured voltage: Not checked", render_inspection_text(inspection))
            reopened = CheckInStorage(storage.database)
            self.assertEqual(reopened.recent()[0].evidence_id, checkin.evidence_id)
            self.assertEqual(reopened.stored_inspections("OLD")[0].evidence_id, inspection.evidence_id)

    def test_existing_rows_receive_stable_ids_without_changing_values(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            path = Path(directory) / "old.sqlite3"
            with closing(sqlite3.connect(path)) as connection:
                with connection:
                    connection.execute("CREATE TABLE checkins (id INTEGER PRIMARY KEY AUTOINCREMENT, recorded_at TEXT NOT NULL, battery_id TEXT NOT NULL, charge_percent INTEGER, state TEXT NOT NULL, health_percent REAL, cycle_count INTEGER, note TEXT NOT NULL DEFAULT '')")
                    connection.execute("INSERT INTO checkins (recorded_at,battery_id,charge_percent,state,health_percent,cycle_count,note) VALUES (?,?,?,?,?,?,?)", ("2026-01-02T12:00:00+00:00", "old-hash", 50, "Charging", None, 2, "kept"))
                    connection.execute("CREATE TABLE stored_battery_inspections (id INTEGER PRIMARY KEY AUTOINCREMENT, profile_id TEXT NOT NULL, checked_at TEXT NOT NULL, physically_inspected INTEGER NOT NULL, swelling INTEGER, leakage INTEGER, unusual_odor INTEGER, unexpected_warmth INTEGER, charge_measured INTEGER NOT NULL, voltage_measured INTEGER NOT NULL, charge_percent INTEGER, voltage REAL)")
                    connection.execute("INSERT INTO stored_battery_inspections (profile_id,checked_at,physically_inspected,swelling,leakage,unusual_odor,unexpected_warmth,charge_measured,voltage_measured,charge_percent,voltage) VALUES (?,?,?,?,?,?,?,?,?,?,?)", ("OLD", "2026-01-03T12:00:00+00:00", 1, 0, 0, 0, 0, 0, 0, None, None))
            storage = CheckInStorage(path)
            checkin = storage.recent()[0]
            inspection = storage.stored_inspections("OLD")[0]
            UUID(checkin.evidence_id)
            UUID(inspection.evidence_id)
            self.assertEqual(checkin.note, "kept")
            self.assertEqual(checkin.charge_percent, 50)
            self.assertEqual(inspection.profile_id, "OLD")
            reopened = CheckInStorage(path)
            self.assertEqual(reopened.recent()[0].evidence_id, checkin.evidence_id)
            self.assertEqual(reopened.stored_inspections("OLD")[0].evidence_id, inspection.evidence_id)
