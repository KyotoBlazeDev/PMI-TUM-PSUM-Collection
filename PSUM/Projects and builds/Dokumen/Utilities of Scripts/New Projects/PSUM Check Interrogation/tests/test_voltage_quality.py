import unittest

from psum.battery.telemetry import _checked_voltage, _temperature_c


class VoltageQualityTests(unittest.TestCase):
    def test_accepts_plausible_voltage(self) -> None:
        self.assertEqual(_checked_voltage(11600, 11100), (11600, None))

    def test_flags_voltage_far_from_design(self) -> None:
        voltage, warning = _checked_voltage(5000, 11100)
        self.assertIsNone(voltage)
        self.assertIn("differs greatly", warning or "")

    def test_converts_wmi_temperature(self) -> None:
        self.assertEqual(_temperature_c(3062), 33.1)
        self.assertIsNone(_temperature_c(0))
