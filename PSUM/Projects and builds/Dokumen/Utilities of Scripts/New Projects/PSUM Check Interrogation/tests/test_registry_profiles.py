import unittest

from psum.battery.registry_profiles import LENOVO_PROFILE_PATH, current_profile, read_battery_profiles


class FakeRegistry:
    def __init__(self) -> None:
        self.data = {
            LENOVO_PROFILE_PATH: {"children": ["Battery1", "CURRENT", "OLD", "Gadget"]},
            f"{LENOVO_PROFILE_PATH}\\Battery1": {"Barcode Number": "CURRENT"},
            f"{LENOVO_PROFILE_PATH}\\CURRENT": {
                "DesignCapacity": 50000, "FullChargeCapacityBeforeGaugeReset": 40000,
                "ChargeStartControl": 0, "ChargeStartPercentage": 45,
                "ChargeStopControl": 0, "ChargeStopPercentage": 70,
            },
            f"{LENOVO_PROFILE_PATH}\\OLD": {
                "DesignCapacity": 40000, "FullChargeCapacityBeforeGaugeReset": 20000,
            },
            f"{LENOVO_PROFILE_PATH}\\Gadget": {"SliderPos": 0},
        }

    def child_names(self, path: str) -> list[str]:
        return list(self.data.get(path, {}).get("children", []))

    def values(self, path: str) -> dict[str, object]:
        return dict(self.data.get(path, {}))


class RegistryProfileTests(unittest.TestCase):
    def test_identifies_current_and_previous_profiles(self) -> None:
        profiles = read_battery_profiles(FakeRegistry())
        self.assertEqual(len(profiles), 2)
        self.assertEqual(current_profile(profiles).profile_id, "CURRENT")  # type: ignore[union-attr]
        self.assertFalse(profiles[1].is_current)

    def test_calculates_stored_health(self) -> None:
        profiles = read_battery_profiles(FakeRegistry())
        self.assertEqual(profiles[0].stored_health_percent, 80.0)
        self.assertEqual(profiles[1].stored_health_percent, 50.0)
