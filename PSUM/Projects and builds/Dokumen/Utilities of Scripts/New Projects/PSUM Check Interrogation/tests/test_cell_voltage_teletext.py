import unittest
from dataclasses import replace
from unittest.mock import patch
import tkinter as tk

from psum.battery.telemetry import BatteryTelemetry, WindowsBatteryProvider
from psum.battery.cell_voltage import estimate_cell_group_voltage, cell_group_voltage_label
from psum.gui.battery_info import detail_rows
from psum.gui.teletext import TeletextWindow, footer_page, page_lines


class CellVoltageTeletextTests(unittest.TestCase):
    def setUp(self):
        self.t = BatteryTelemetry(chemistry='Lithium-ion', design_voltage_mv=11100,
                                  voltage_mv=12000, charge_percent=50,
                                  design_capacity_mwh=50000, full_charge_capacity_mwh=40000,
                                  remaining_capacity_mwh=20000)

    def test_three_series_groups_and_copyable_label(self):
        result = estimate_cell_group_voltage(self.t)
        self.assertEqual((result.series_groups, result.average_voltage_v), (3, 4))
        self.assertIn('ESTIMATED; series count inferred', cell_group_voltage_label(self.t))
        self.assertTrue(any('4.000 V' in value for _, value, _ in detail_rows(self.t)))
        self.assertEqual(self.t.voltage_mv, 12000)

    def test_estimate_adapts_to_different_series_counts_without_topology_label(self):
        for count in (1, 2, 3, 4, 6, 8):
            with self.subTest(count=count):
                t = replace(self.t, design_voltage_mv=3700 * count, voltage_mv=4000 * count)
                result = estimate_cell_group_voltage(t)
                self.assertEqual((result.series_groups, result.average_voltage_v), (count, 4))
                self.assertNotIn(f'{count}S', cell_group_voltage_label(t))
                self.assertIn('series count inferred', cell_group_voltage_label(t))

    def test_native_design_voltage_alias_reaches_estimator(self):
        for first in (None, 0, 0xFFFFFFFF):
            with self.subTest(first=first):
                import json
                scripts = []
                def runner(script):
                    scripts.append(script)
                    if 'BatteryStaticData' in script:
                        return json.dumps({'DesignedVoltage': first, 'DesignVoltage': 11100,
                                           'Chemistry': 'LION'})
                    if 'root/wmi BatteryStatus' in script:
                        return '{"Voltage":12000}'
                    return '{}'
                with patch('psum.battery.telemetry.read_battery_profiles', return_value=[]):
                    t = WindowsBatteryProvider(runner).read()
                self.assertTrue(any('DesignedVoltage,DesignVoltage' in script for script in scripts))
                self.assertEqual(t.design_voltage_mv, 11100)
                self.assertEqual(t.design_voltage_source, 'Windows WMI BatteryStaticData.DesignVoltage')
                self.assertEqual(estimate_cell_group_voltage(t).average_voltage_v, 4)

    def test_withholds_invalid_unsupported_or_mismatched_inputs(self):
        for changes in ({'chemistry': None}, {'chemistry': 'NiMH'},
                        {'design_voltage_mv': None}, {'design_voltage_mv': 0},
                        {'design_voltage_mv': float('nan')}, {'design_voltage_mv': 12000},
                        {'design_voltage_mv': 28000}, {'voltage_mv': None},
                        {'voltage_mv': float('inf')}, {'voltage_mv': 14000},
                        {'voltage_warning': 'Implausible'}, {'per_battery_issue': 'Multiple packs'}):
            with self.subTest(changes=changes):
                self.assertIsNone(estimate_cell_group_voltage(replace(self.t, **changes)).average_voltage_v)

    def test_pages_keep_unknown_and_uncertain_values(self):
        self.assertIn('NO BATTERY READING', page_lines(100, None))
        t = replace(self.t, remaining_capacity_mwh=45000, device_id='PRIVATE-ID')
        health = '\n'.join(page_lines(102, t))
        self.assertIn('Uncertain', health)
        self.assertIn('Health            --', health)
        self.assertIn('ESTIMATED group average:', health)
        for page in range(100, 104):
            self.assertNotIn('PRIVATE-ID', '\n'.join(page_lines(page, t)))
        self.assertEqual([footer_page(x, 800) for x in (-1, 0, 200, 400, 600, 800)],
                         [100, 100, 101, 102, 103, 103])

    def test_tk_pages_resize_refresh_and_update(self):
        root = tk.Tk()
        calls = []
        try:
            root.withdraw()
            window = TeletextWindow(root, self.t, '12:34:56', lambda: calls.append('refresh'))
            window.update()
            for page in range(100, 104):
                window.choose(page)
                window.update()
                self.assertTrue(window.canvas.find_all())
                texts = [window.canvas.itemcget(item, 'text') for item in window.canvas.find_all()
                         if window.canvas.type(item) == 'text']
                self.assertTrue(all(len(text) <= 40 for text in texts))
            window.step(1)
            self.assertEqual(window.page, 100)
            window.geometry('600x430')
            window.update()
            for item in window.canvas.find_all():
                if window.canvas.type(item) == 'text':
                    box = window.canvas.bbox(item)
                    self.assertLessEqual(box[2], window.canvas.winfo_width() + 2)
                    self.assertLessEqual(box[3], window.canvas.winfo_height() + 2)
            window.update_reading(None, None, 'READ FAILED')
            self.assertEqual(window.read_state, 'READ FAILED')
            self.assertIsNone(window.telemetry)
            window.focus_force()
            window.event_generate('<F5>')
            window.update()
            self.assertEqual(calls, ['refresh'])
            window.destroy()
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
