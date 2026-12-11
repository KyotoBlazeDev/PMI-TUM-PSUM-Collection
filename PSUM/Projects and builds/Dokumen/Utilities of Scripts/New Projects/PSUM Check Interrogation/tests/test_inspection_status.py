import unittest
from datetime import datetime, timedelta

from psum.checkin.inspection_status import inspection_action
from psum.checkin.model import BatteryLifecycle, StoredBatteryInspection
from psum.checkin.validation import validate_stored_inspection


def inspection(when: datetime, *, swelling: bool = False) -> StoredBatteryInspection:
    return StoredBatteryInspection(
        profile_id="BATTERY", checked_at=when, physically_inspected=True,
        swelling=swelling, leakage=False, unusual_odor=False,
        unexpected_warmth=False, charge_measured=False, voltage_measured=False,
    )


class InspectionActionTests(unittest.TestCase):
    def test_hazard_and_recycled_priority(self) -> None:
        now = datetime.now().astimezone()
        hazard = inspection(now, swelling=True)
        self.assertIn("STOP CHECK", inspection_action(BatteryLifecycle.ATTENTION_REQUIRED, hazard, now))
        self.assertIn("closed", inspection_action(BatteryLifecycle.RECYCLED, hazard, now))

    def test_due_dates(self) -> None:
        now = datetime.now().astimezone()
        self.assertEqual("CHECK DUE", inspection_action(BatteryLifecycle.STORED, None, now))
        self.assertEqual("CHECK OVERDUE", inspection_action(
            BatteryLifecycle.STORED, inspection(now - timedelta(days=130)), now
        ))
        self.assertIn("Next check", inspection_action(
            BatteryLifecycle.STORED, inspection(now - timedelta(days=1)), now
        ))

    def test_hazard_cannot_keep_measurements(self) -> None:
        unsafe = StoredBatteryInspection(
            profile_id="BATTERY", checked_at=datetime.now().astimezone(),
            physically_inspected=True, swelling=True, leakage=False,
            unusual_odor=False, unexpected_warmth=False,
            charge_measured=True, voltage_measured=False, charge_percent=50,
        )
        self.assertTrue(any("Stop the check" in error
                            for error in validate_stored_inspection(unsafe)))


if __name__ == "__main__":
    unittest.main()
