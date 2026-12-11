import unittest

from psum.battery.identity import battery_identity
from psum.battery.telemetry import BatteryTelemetry


class IdentityTests(unittest.TestCase):
    def test_identity_is_stable_and_does_not_expose_device_id(self) -> None:
        telemetry = BatteryTelemetry(name="BAT", device_id="secret-serial", manufacturer="Example")
        first = battery_identity(telemetry)
        self.assertEqual(first, battery_identity(telemetry))
        self.assertNotIn("secret-serial", first)
        self.assertEqual(len(first), 16)
