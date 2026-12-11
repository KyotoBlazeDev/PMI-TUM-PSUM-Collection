import unittest
from datetime import datetime

from psum.checkin.model import BatteryLifecycle, StoredBatteryInspection
from psum.gui.battery_storage import _needs_service_attention


class RecycledAlertTests(unittest.TestCase):
    def test_recycled_battery_clears_previous_inspection_alert(self) -> None:
        inspection = StoredBatteryInspection(
            profile_id="OLD", checked_at=datetime.now().astimezone(),
            physically_inspected=True, swelling=True, leakage=False,
            unusual_odor=False, unexpected_warmth=False,
            charge_measured=False, voltage_measured=False,
        )
        self.assertEqual(inspection.result, "STOP CHECK")
        self.assertTrue(_needs_service_attention(BatteryLifecycle.ATTENTION_REQUIRED, inspection))
        self.assertFalse(_needs_service_attention(BatteryLifecycle.RECYCLED, inspection))
        self.assertTrue(_needs_service_attention(BatteryLifecycle.RETIRED, inspection))


if __name__ == "__main__":
    unittest.main()
