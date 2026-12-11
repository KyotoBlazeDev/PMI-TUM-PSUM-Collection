import csv
import io
import unittest
from datetime import datetime, timezone

from psum.battery.lenovo_snapshot import LenovoBatterySnapshot
from psum.checkin.csv_export import (
    CHECKIN_COLUMNS, SNAPSHOT_COLUMNS, checkin_rows, render_csv, snapshot_rows,
)
from psum.checkin.model import BatteryCheckIn


class CsvExportTests(unittest.TestCase):
    def test_checkin_preserves_evidence_and_escapes_formula_note(self):
        item = BatteryCheckIn(datetime(2026, 10, 1, tzinfo=timezone.utc), "battery-A",
                              75, "Discharging", None, 42, '=HYPERLINK("bad")',
                              evidence_id="evidence-1")
        rendered = render_csv(CHECKIN_COLUMNS, checkin_rows([item]))
        records = list(csv.DictReader(io.StringIO(rendered)))
        self.assertEqual(records[0]["evidence_id"], "evidence-1")
        self.assertEqual(records[0]["note"], '\'=HYPERLINK("bad")')
        self.assertEqual(records[0]["health_percent"], "")

    def test_snapshot_exports_all_fields_with_query_time(self):
        item = LenovoBatterySnapshot(1, "capture-1", datetime(2026, 10, 1,
                                    tzinfo=timezone.utc), {"Voltage": "12,4V"})
        rendered = render_csv(SNAPSHOT_COLUMNS, snapshot_rows([item]))
        records = list(csv.DictReader(io.StringIO(rendered)))
        self.assertEqual(records[0]["capture_id"], "capture-1")
        self.assertEqual(records[0]["Voltage"], "12,4V")
        self.assertEqual(records[0]["psum_queried_at"], "2026-10-01T00:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
