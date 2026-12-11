import unittest

from psum.battery.charging_state import ChargingState, charging_state
from psum.battery.telemetry import BatteryTelemetry


class ChargingStateTests(unittest.TestCase):
    def test_charging_takes_precedence(self) -> None:
        value = BatteryTelemetry(charge_percent=72, ac_connected=True, charging=True)
        self.assertEqual(charging_state(value), ChargingState.CHARGING)

    def test_full_when_connected_at_100_percent(self) -> None:
        value = BatteryTelemetry(charge_percent=100, ac_connected=True, charging=False)
        self.assertEqual(charging_state(value), ChargingState.FULL)

    def test_discharging_when_ac_is_offline(self) -> None:
        value = BatteryTelemetry(charge_percent=50, ac_connected=False, charging=False)
        self.assertEqual(charging_state(value), ChargingState.DISCHARGING)

    def test_ac_connected_without_charging_is_idle_not_paused(self) -> None:
        value = BatteryTelemetry(charge_percent=70, ac_connected=True, charging=False)
        self.assertEqual(charging_state(value), ChargingState.IDLE)

    def test_pause_requires_explicit_confirmation(self) -> None:
        value = BatteryTelemetry(charge_percent=70, ac_connected=True, charging=False,
                                 confirmed_charging_pause=True)
        self.assertEqual(charging_state(value), ChargingState.CHARGING_PAUSED)

    def test_unknown_charging_flag_does_not_imply_idle(self) -> None:
        value = BatteryTelemetry(charge_percent=70, ac_connected=True, charging=None)
        self.assertEqual(charging_state(value), ChargingState.UNKNOWN)
