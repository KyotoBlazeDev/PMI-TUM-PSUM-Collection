import json
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from psum.battery.lenovo_snapshot import LenovoBatteryProvider
from psum.checkin.storage import CheckInStorage


class LenovoSnapshotTests(unittest.TestCase):
    def test_reads_single_lenovo_row_without_changing_values(self) -> None:
        sample = {
            "BarCode": "C6KS1C10016", "BatteryID": 1,
            "DesignCapacity": "45,73Wh", "Temperature": "30℃",
        }
        scripts = []
        provider = LenovoBatteryProvider(
            lambda script: scripts.append(script) or json.dumps(sample, ensure_ascii=False)
        )
        rows = provider.read()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["DesignCapacity"], "45,73Wh")
        self.assertEqual(rows[0]["Temperature"], "30℃")
        self.assertIn("Get-CimInstance -Namespace 'root/Lenovo'", scripts[0])
        self.assertNotIn("Set-CimInstance", scripts[0])

    def test_same_day_launch_updates_one_battery_row(self) -> None:
        database = Path(__file__).resolve().parents[1] / f".lenovo-test-{uuid4().hex}.sqlite3"
        try:
            storage = CheckInStorage(database)
            row = {"BarCode": "C6KS1C10016", "BatteryID": 1, "BatteryHealth": "Green"}
            first = datetime.now().astimezone().replace(hour=10, minute=0)
            self.assertEqual(storage.add_lenovo_snapshot_batch([row], first), 1)
            original = storage.recent_lenovo_snapshots()[0]
            row["BatteryHealth"] = "Yellow"
            self.assertEqual(storage.add_lenovo_snapshot_batch([row], first + timedelta(minutes=6)), 1)
            snapshots = storage.recent_lenovo_snapshots()
            self.assertEqual(len(snapshots), 1)
            self.assertEqual(snapshots[0].id, original.id)
            self.assertNotEqual(snapshots[0].capture_id, original.capture_id)
            self.assertEqual(snapshots[0].data["BatteryHealth"], "Yellow")
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute(
                    "SELECT COUNT(*) FROM lenovo_battery_snapshot_revisions"
                ).fetchone()[0], 1)
            storage.add_lenovo_snapshot_batch(
                [{"BarCode": "OTHER", "BatteryID": 2}], first + timedelta(minutes=7)
            )
            storage.add_lenovo_snapshot_batch([row], first + timedelta(days=1))
            self.assertEqual(len(storage.recent_lenovo_snapshots()), 3)
        finally:
            database.unlink(missing_ok=True)

    def test_existing_same_day_duplicates_are_consolidated(self) -> None:
        database = Path(__file__).resolve().parents[1] / f".lenovo-test-{uuid4().hex}.sqlite3"
        try:
            with closing(sqlite3.connect(database)) as connection:
              with connection:
                connection.execute(
                    """CREATE TABLE lenovo_battery_snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, capture_id TEXT NOT NULL,
                        captured_at TEXT NOT NULL, battery_id TEXT, barcode TEXT,
                        data_json TEXT NOT NULL)"""
                )
                for minute, health in ((10, "Green"), (16, "Yellow")):
                    connection.execute(
                        """INSERT INTO lenovo_battery_snapshots
                           (capture_id, captured_at, battery_id, barcode, data_json)
                           VALUES (?, ?, ?, ?, ?)""",
                        (str(minute), f"2026-09-25T20:{minute:02d}:00+07:00", "1",
                         "C6KS1C10016", json.dumps({"BatteryHealth": health})),
                    )
            storage = CheckInStorage(database)
            self.assertEqual(len(storage.recent_lenovo_snapshots()), 1)
            self.assertEqual(storage.recent_lenovo_snapshots()[0].data["BatteryHealth"], "Yellow")
            CheckInStorage(database)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute(
                    "SELECT COUNT(*) FROM lenovo_battery_snapshot_revisions"
                ).fetchone()[0], 1)
        finally:
            database.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
