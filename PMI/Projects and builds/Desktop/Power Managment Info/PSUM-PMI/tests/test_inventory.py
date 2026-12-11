import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from main import merge_battery_data, chemistry_text, voltage_text


class InventoryTests(unittest.TestCase):
    def test_voltage_sources_and_units(self):
        self.assertEqual(voltage_text(11260, windows=True), '11.260 V')
        self.assertEqual(voltage_text(0, windows=True), 'Not reported')
        self.assertEqual(voltage_text('11,1V'), '11.1 V')
        self.assertEqual(voltage_text('12,46V'), '12.46 V')
        self.assertEqual(voltage_text('11100'), '11100 (as reported)')
        data = {'Basic': [{'DesignVoltage': 11260}],
                'Lenovo': [{'DesignVoltage': '11,1V', 'Voltage': '12,46V'}]}
        pack = merge_battery_data(data)[0]
        self.assertEqual(pack['DesignVoltage'], 11260)
        self.assertEqual(pack['LenovoSnapshots'][0]['DesignVoltage'], '11.1 V')

    def test_chemistry_formats(self):
        self.assertEqual(chemistry_text(6, cim=True), 'Lithium ion')
        self.assertEqual(chemistry_text(int.from_bytes(b'LION', 'little')), 'Lithium ion')
        self.assertEqual(chemistry_text(list(b'NiMH')), 'Nickel metal hydride')
        self.assertEqual(chemistry_text('LiP'), 'Lithium polymer')
        self.assertEqual(chemistry_text('Future chemistry'), 'Future chemistry')
        self.assertEqual(chemistry_text(None), 'Not reported')

    def test_lenovo_snapshot_is_separate_from_windows(self):
        data = self.sample()
        data['Static'][0]['Chemistry'] = list(b'LION')
        data['Lenovo'] = [{'DeviceChemistry': 'LiP', 'FirmwareVersion': '0000-0000-0000-0000'}]
        a, b = merge_battery_data(data)
        self.assertEqual(a['WindowsChemistry'], 'Lithium ion')
        self.assertEqual(a['LenovoSnapshots'][0]['Chemistry'], 'Lithium polymer')
        self.assertEqual(a['LenovoSnapshots'][0]['Firmware'], '0000-0000-0000-0000')
        self.assertEqual(b['WindowsChemistry'], 'Not reported')
        self.assertNotIn('FirmwareVersion', a)

    def sample(self):
        return {
            'Static': [{'InstanceName': 'A', 'DesignedCapacity': 50000, 'Capabilities': 0},
                       {'InstanceName': 'B', 'DesignedCapacity': 60000, 'Capabilities': 0}],
            'Full': [{'InstanceName': 'B', 'FullChargedCapacity': 54000},
                     {'InstanceName': 'a', 'FullChargedCapacity': 40000}],
            'Live': [{'InstanceName': 'A', 'Voltage': 12000, 'RemainingCapacity': 20000,
                      'Charging': False, 'Discharging': True, 'DischargeRate': 10000}],
            'Cycles': [{'InstanceName': 'A', 'CycleCount': 0}],
        }

    def test_identity_join_and_units(self):
        a, b = merge_battery_data(self.sample())
        self.assertEqual(a['FullChargeCapacity'], 40000)
        self.assertEqual(b['FullChargeCapacity'], 54000)
        self.assertEqual(a['EstimatedChargeRemaining'], 50)
        self.assertEqual(a['VoltageV'], 12)
        self.assertEqual(a['PowerW'], 10)
        self.assertEqual(a['PackState'], 'Discharging')
        self.assertEqual(a['CycleCount'], 0)
        self.assertIsNone(b['PowerW'])

    def test_unknown_relative_and_ambiguous(self):
        data = self.sample()
        data['Static'][0]['Capabilities'] = 0x40000000
        a = merge_battery_data(data)[0]
        self.assertIsNone(a['DesignCapacity'])
        self.assertIsNone(a['PowerW'])
        data = self.sample()
        data['Live'][0]['DischargeRate'] = 0x80000000
        data['Cycles'][0]['CycleCount'] = 0xFFFFFFFF
        a = merge_battery_data(data)[0]
        self.assertIsNone(a['PowerW'])
        self.assertIsNone(a['CycleCount'])
        data['Full'].append({'InstanceName': 'A', 'FullChargedCapacity': 99999})
        self.assertIsNone(merge_battery_data(data)[0]['FullChargeCapacity'])

    def test_basic_fallback_and_zero_rate(self):
        result = merge_battery_data({'Basic': [{'Name': 'Pack'}], 'Warnings': ['WMI unavailable']})
        self.assertEqual(result[0]['Name'], 'Pack')
        self.assertEqual(result[0]['ProviderWarnings'], ['WMI unavailable'])
        data = self.sample()
        data['Live'][0]['DischargeRate'] = 0
        self.assertEqual(merge_battery_data(data)[0]['PowerW'], 0)

    def test_static_failure_retains_details_without_guessing_units(self):
        data = self.sample()
        data['Static'] = []
        pack = merge_battery_data(data)[0]
        self.assertEqual(pack['CycleCount'], 0)
        self.assertEqual(pack['VoltageV'], 12)
        self.assertIsNone(pack['PowerW'])
        self.assertIsNone(pack['FullChargeCapacity'])


if __name__ == '__main__':
    unittest.main()
