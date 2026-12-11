import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from psum.checkin.model import BatteryCheckIn, BatteryLifecycle, StoredBatteryInspection
from psum.checkin.schedule import add_months, next_stored_battery_check
from psum.checkin.storage import CheckInStorage
from psum.checkin.validation import validate_checkin
from psum.battery.registry_profiles import RegistryBatteryProfile
from psum.gui.battery_storage import _inspection_text
from psum.gui.stored_battery_history import _history_values


class CheckInTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            storage = CheckInStorage(Path(directory) / "test.sqlite3")
            checkin = BatteryCheckIn(datetime(2026, 1, 2, tzinfo=timezone.utc), "battery", 80, "Charging", 91.2, 42, "ok")
            row_id = storage.add(checkin)
            loaded = storage.recent()[0]
            self.assertGreater(row_id, 0)
            self.assertEqual(loaded.note, "ok")
            self.assertEqual(loaded.charge_percent, 80)

    def test_delete_removes_only_selected_checkin(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            database = Path(directory) / "test.sqlite3"
            storage = CheckInStorage(database)
            first = storage.add(BatteryCheckIn(datetime(2026, 1, 2, tzinfo=timezone.utc), "battery", 80, "Charging", 91.2, 42))
            second = storage.add(BatteryCheckIn(datetime(2026, 1, 3, tzinfo=timezone.utc), "battery", 90, "Full", 91.2, 42))
            self.assertTrue(storage.delete(first))
            self.assertFalse(storage.delete(first))
            self.assertEqual([item.id for item in CheckInStorage(database).recent()], [second])

    def test_validation_rejects_invalid_charge(self) -> None:
        checkin = BatteryCheckIn(datetime.now(timezone.utc), "battery", 101, "Unknown", None, None)
        self.assertTrue(validate_checkin(checkin))

    def test_stored_inspection_round_trip_and_result(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            storage = CheckInStorage(Path(directory) / "test.sqlite3")
            inspection = StoredBatteryInspection(
                profile_id="OLD-BATTERY", checked_at=datetime(2026, 9, 20, 12, 15, tzinfo=timezone.utc),
                physically_inspected=True, swelling=False, leakage=False,
                unusual_odor=False, unexpected_warmth=False,
                charge_measured=True, voltage_measured=True,
                charge_percent=43, voltage=11.42,
            )
            storage.add_stored_inspection(inspection)
            loaded = storage.latest_stored_inspection("OLD-BATTERY")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.result, "CHECK COMPLETE")  # type: ignore[union-attr]
            self.assertEqual(loaded.charge_percent, 43)  # type: ignore[union-attr]
            self.assertEqual(loaded.voltage, 11.42)  # type: ignore[union-attr]

    def test_hazard_requires_attention(self) -> None:
        inspection = StoredBatteryInspection(
            profile_id="OLD", checked_at=datetime.now(timezone.utc), physically_inspected=True,
            swelling=True, leakage=False, unusual_odor=False, unexpected_warmth=False,
            charge_measured=False, voltage_measured=False,
        )
        self.assertEqual(inspection.result, "STOP CHECK")

    def test_hazard_display_stops_measurements_and_schedule(self) -> None:
        profile = RegistryBatteryProfile(
            profile_id="OLD", is_current=False, slot=None,
            design_capacity_mwh=40000, full_charge_before_reset_mwh=20000,
            charge_start_percent=None, charge_stop_percent=None,
            charge_start_enabled=None, charge_stop_enabled=None, error_code=None,
        )
        inspection = StoredBatteryInspection(
            profile_id="OLD", checked_at=datetime.now(timezone.utc), physically_inspected=True,
            swelling=True, leakage=False, unusual_odor=False, unexpected_warmth=False,
            charge_measured=False, voltage_measured=False,
        )
        rendered = _inspection_text(profile, inspection)
        self.assertIn("[!!] Swelling or deformation observed", rendered)
        self.assertIn("Charge: SKIPPED, safety concern", rendered)
        self.assertIn("Remove from storage and arrange safe recycling", rendered)
        self.assertNotIn("Next check", rendered)

    def test_stored_history_is_newest_first(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            storage = CheckInStorage(Path(directory) / "test.sqlite3")
            for day in (1, 2):
                storage.add_stored_inspection(StoredBatteryInspection(
                    profile_id="OLD", checked_at=datetime(2026, 9, day, tzinfo=timezone.utc),
                    physically_inspected=True, swelling=False, leakage=False,
                    unusual_odor=False, unexpected_warmth=False,
                    charge_measured=False, voltage_measured=False,
                ))
            history = storage.stored_inspections("OLD")
            self.assertEqual(history[0].checked_at.day, 2)
            self.assertEqual(history[1].checked_at.day, 1)
            self.assertEqual(_history_values(history[0])[3], "No hazards reported")

    def test_complete_stored_check_is_due_in_four_calendar_months(self) -> None:
        inspection = StoredBatteryInspection(
            profile_id="OLD", checked_at=datetime(2026, 10, 31, tzinfo=timezone.utc),
            physically_inspected=True, swelling=False, leakage=False,
            unusual_odor=False, unexpected_warmth=False,
            charge_measured=False, voltage_measured=False,
        )
        due = next_stored_battery_check(inspection, BatteryLifecycle.STORED)
        self.assertEqual(due, datetime(2027, 2, 28, tzinfo=timezone.utc))
        self.assertEqual(add_months(datetime(2026, 9, 21, tzinfo=timezone.utc), 4).month, 1)

    def test_retired_and_hazardous_batteries_have_no_routine_due_date(self) -> None:
        self.assertIsNone(next_stored_battery_check(None, BatteryLifecycle.RETIRED))
        self.assertIsNone(next_stored_battery_check(None, BatteryLifecycle.ATTENTION_REQUIRED))

    def test_lifecycle_round_trip(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            storage = CheckInStorage(Path(directory) / "test.sqlite3")
            storage.set_lifecycle("OLD", BatteryLifecycle.RECYCLED)
            self.assertEqual(
                storage.get_lifecycle("OLD", BatteryLifecycle.UNKNOWN_HISTORICAL),
                BatteryLifecycle.RECYCLED,
            )
