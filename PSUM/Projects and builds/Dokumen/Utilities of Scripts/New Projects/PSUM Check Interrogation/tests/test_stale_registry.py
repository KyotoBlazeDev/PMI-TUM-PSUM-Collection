import unittest
from unittest.mock import MagicMock, patch

from psum.battery.health import calculate_health
from psum.battery.registry_profiles import RegistryBatteryProfile, WindowsRegistryReader
from psum.battery.telemetry import WindowsBatteryProvider, _battery_rate
from psum.checkin.model import BatteryLifecycle
from psum.gui.battery_storage import _default_lifecycle
from psum.gui.data_sources import _threshold


class StaleRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = RegistryBatteryProfile(
            profile_id="STALE", is_current=True, slot="Battery1",
            design_capacity_mwh=39960, full_charge_before_reset_mwh=28620,
            charge_start_percent=45, charge_stop_percent=70,
            charge_start_enabled=None, charge_stop_enabled=False, error_code=2,
        )

    def test_cached_design_does_not_fill_missing_live_capacity(self) -> None:
        def query(script: str) -> str:
            return '{"FullChargedCapacity":17260}' if 'BatteryFullChargedCapacity' in script else '{}'

        with patch('psum.battery.telemetry.read_battery_profiles', return_value=[self.profile]):
            telemetry = WindowsBatteryProvider(query).read()
        self.assertIsNone(telemetry.design_capacity_mwh)
        self.assertIsNone(telemetry.design_capacity_source)
        self.assertEqual(telemetry.full_charge_capacity_mwh, 17260)
        self.assertIsNone(calculate_health(telemetry).percent)
        self.assertEqual(telemetry.registry_profiles, (self.profile,))

    def test_slot_mapping_does_not_confirm_installed_lifecycle(self) -> None:
        self.assertEqual(_default_lifecycle(self.profile, None), BatteryLifecycle.UNKNOWN_HISTORICAL)

    def test_threshold_flags_remain_separate_and_unknown(self) -> None:
        self.assertEqual(_threshold(self.profile), 'Start 45% (unknown); stop 70% (disabled); cached')

    def test_registry_access_is_read_only(self) -> None:
        registry = MagicMock()
        registry.EnumKey.side_effect = OSError
        registry.EnumValue.side_effect = OSError
        with patch('psum.battery.registry_profiles.winreg', registry):
            reader = WindowsRegistryReader()
            reader.child_names('test')
            reader.values('test')
        self.assertEqual(registry.OpenKey.call_count, 2)
        for call in registry.OpenKey.call_args_list:
            self.assertEqual(call.args, (registry.HKEY_LOCAL_MACHINE, 'test', 0, registry.KEY_READ))
        registry.SetValueEx.assert_not_called()
        registry.CreateKey.assert_not_called()

    def test_windows_battery_status_uses_separate_charge_rates(self) -> None:
        self.assertEqual(_battery_rate(28243, 0), 28243)
        self.assertEqual(_battery_rate(0, 12500), -12500)
        self.assertIsNone(_battery_rate(0, 0))

    def test_legacy_wmi_reads_design_capacity_without_cim_failure(self) -> None:
        calls = []

        def query(script: str) -> str:
            calls.append(script)
            if 'Get-WmiObject' in script and 'BatteryStaticData' in script:
                return '{"DesignedCapacity":45730,"ManufactureName":"Celxpert"}'
            if 'BatteryFullChargedCapacity' in script:
                return '{"FullChargedCapacity":37050}'
            return '{}'

        with patch('psum.battery.telemetry.read_battery_profiles', return_value=[self.profile]):
            telemetry = WindowsBatteryProvider(query).read()
        self.assertTrue(any('Get-WmiObject' in call for call in calls))
        self.assertFalse(any('Get-CimInstance' in call and 'BatteryStaticData' in call for call in calls))
        self.assertEqual(telemetry.design_capacity_mwh, 45730)
        self.assertEqual(telemetry.design_capacity_source, 'Windows battery static data')
        self.assertEqual(calculate_health(telemetry).percent, 81.0)

    def test_multiple_batteries_do_not_mix_per_battery_rows(self) -> None:
        def query(script: str) -> str:
            if 'BatteryStatus' in script:
                return '[{"InstanceName":"A","RemainingCapacity":10000},{"InstanceName":"B","RemainingCapacity":20000}]'
            if 'BatteryFullChargedCapacity' in script:
                return '[{"InstanceName":"B","FullChargedCapacity":30000},{"InstanceName":"A","FullChargedCapacity":40000}]'
            return '{}'

        with patch('psum.battery.telemetry.read_battery_profiles', return_value=[self.profile]), \
             patch.object(WindowsBatteryProvider, '_read_system_status', return_value={
                 'charge_percent': 60, 'runtime_min': 90, 'ac_connected': True,
                 'charging': False, 'battery_saver': False,
             }):
            telemetry = WindowsBatteryProvider(query).read()
        self.assertEqual(telemetry.charge_percent, 60)
        self.assertIsNone(telemetry.remaining_capacity_mwh)
        self.assertIsNone(telemetry.full_charge_capacity_mwh)
        self.assertIsNone(telemetry.registry_profile_id)
        self.assertIsNotNone(telemetry.per_battery_issue)

    def test_disagreeing_single_wmi_identities_are_not_combined(self) -> None:
        def query(script: str) -> str:
            if 'BatteryStatus' in script:
                return '{"InstanceName":"A","RemainingCapacity":10000}'
            if 'BatteryFullChargedCapacity' in script:
                return '{"InstanceName":"B","FullChargedCapacity":30000}'
            return '{}'

        with patch('psum.battery.telemetry.read_battery_profiles', return_value=[]):
            telemetry = WindowsBatteryProvider(query).read()
        self.assertIsNone(telemetry.remaining_capacity_mwh)
        self.assertIsNone(telemetry.full_charge_capacity_mwh)
        self.assertIsNotNone(telemetry.per_battery_issue)
