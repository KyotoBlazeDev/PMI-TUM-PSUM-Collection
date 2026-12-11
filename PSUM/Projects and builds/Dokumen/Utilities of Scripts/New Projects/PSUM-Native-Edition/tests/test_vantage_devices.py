import unittest
from unittest.mock import patch

from psum.collector import vantage_devices as devices


class DeviceTests(unittest.TestCase):
    def test_localized_plan_names(self):
        guid = "381b4222-f694-41f0-9685-ff5bb260df2e"
        plans = devices.parse_plans(f"Skema: {guid}  (Seimbang) *\n")
        self.assertEqual(plans, [{"guid": guid, "name": "Seimbang", "active": True}])

    def test_unknown_battery_values(self):
        result = devices.decode_power(devices.SystemPowerStatus(255, 255, 255, 0, 0xFFFFFFFF, 0xFFFFFFFF))
        for name in ("ac_connected", "battery_present", "charging", "charge_percent", "remaining_seconds"):
            self.assertIsNone(result[name])

    def test_no_battery(self):
        result = devices.decode_power(devices.SystemPowerStatus(1, 128, 0, 0, 0xFFFFFFFF, 0xFFFFFFFF))
        self.assertFalse(result['battery_present'])
        self.assertIsNone(result['charge_percent'])

    def test_missing_plan_never_changes_settings(self):
        with patch.object(devices, "power_plans", return_value=[]), patch.object(devices, "powercfg") as command:
            with self.assertRaises(ValueError):
                devices.set_power_plan("381b4222-f694-41f0-9685-ff5bb260df2e")
            command.assert_not_called()

    def test_plan_change_verified(self):
        guid = "381b4222-f694-41f0-9685-ff5bb260df2e"
        with patch.object(devices, "power_plans", side_effect=[[{"guid": guid, "active": False}], [{"guid": guid, "active": True}]]), patch.object(devices, "powercfg") as command:
            devices.set_power_plan(guid)
            command.assert_called_once_with("/setactive", guid)

    def test_brightness_invalid_input_never_queries(self):
        with patch.object(devices, "monitors") as monitors:
            for level in (-1, 101, True, "50"):
                with self.assertRaises(ValueError):
                    devices.set_brightness("display", level)
            monitors.assert_not_called()

    def test_brightness_error_return_is_not_success(self):
        with patch.object(devices, "monitors", return_value=[{"InstanceName": "display", "Level": [50]}]), patch.object(devices, "powershell_json", return_value=[{"ReturnValue": 1}]):
            with self.assertRaises(RuntimeError):
                devices.set_brightness("display", 50)

    def test_brightness_requires_readback(self):
        before = {"InstanceName": "display", "Level": [50], "CurrentBrightness": 40}
        with patch.object(devices, "monitors", return_value=[before]), patch.object(devices, "powershell_json", return_value=[{"ReturnValue": 0}]):
            with self.assertRaises(RuntimeError):
                devices.set_brightness("display", 50)

    def test_brightness_success_and_instance_escaping(self):
        instance = "display'one"
        before = {"InstanceName": instance, "Level": [40,50], "CurrentBrightness": 40}
        after = {**before, "CurrentBrightness": 50}
        with patch.object(devices, "monitors", side_effect=[[before], [after]]), patch.object(devices, "powershell_json", return_value=[{"ReturnValue": 0}]) as invoke:
            self.assertEqual(devices.set_brightness(instance, 50), [after])
            self.assertIn("'display''one'", invoke.call_args.args[0])


if __name__ == "__main__":
    unittest.main()

