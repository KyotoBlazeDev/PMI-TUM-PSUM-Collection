import unittest
import tkinter as tk
from dataclasses import replace

from psum.battery.telemetry import BatteryTelemetry
from psum.battery.design_reference import with_lenovo_design_reference
from psum.battery.cell_voltage import estimate_cell_group_voltage, cell_group_voltage_label
from psum.gui.teletext import page_lines
from psum.gui.battery_info import detail_rows
from psum.gui.dashboard import Dashboard, display_scale


class DesignReferenceTests(unittest.TestCase):
    def setUp(self):
        self.t = BatteryTelemetry(name='LNV-01AV448', manufacturer='Celxpert',
                                  chemistry='Lithium-ion', voltage_mv=11961)
        self.row = {'FRUPartNumber': '01AV448', 'Manufacturer': 'Celxpert', 'DesignVoltage': '11,1V'}

    def test_reference_drives_estimate_without_filling_live_design(self):
        t = with_lenovo_design_reference(self.t, [self.row], '2026-10-13T21:00:00+07:00')
        self.assertIsNone(t.design_voltage_mv)
        self.assertEqual(t.lenovo_design_reference_mv, 11100)
        result = estimate_cell_group_voltage(t)
        self.assertEqual(result.series_groups, 3)
        self.assertAlmostEqual(result.average_voltage_v, 3.987)
        self.assertIn('freshness unknown', cell_group_voltage_label(t))
        self.assertIn('Cached Lenovo design reference:', page_lines(102, t))
        self.assertTrue(any('3.987' in value for _, value, _ in detail_rows(t)))

    def test_rejects_ambiguous_conflicting_missing_and_invalid_references(self):
        cases = [([], self.t), ([self.row, self.row], self.t),
                 ([dict(self.row, FRUPartNumber='OTHER')], self.t),
                 ([dict(self.row, Manufacturer='OTHER')], self.t),
                 ([dict(self.row, BarCode='OLD')], replace(self.t, registry_profile_id='NEW')),
                 ([self.row], replace(self.t, per_battery_issue='Multiple batteries')),
                 ([self.row], replace(self.t, name=None)),
                 ([self.row], replace(self.t, device_name='OTHER'))]
        for bad in ('11.1V unknown', True, None, 'NaN', '0V', '11100mV'):
            cases.append(([dict(self.row, DesignVoltage=bad)], self.t))
        for rows, original in cases:
            with self.subTest(rows=rows):
                t = with_lenovo_design_reference(original, rows, None)
                self.assertIsNone(t.lenovo_design_reference_mv)
                self.assertTrue(t.lenovo_design_reference_issue)
                self.assertIsNone(estimate_cell_group_voltage(t).average_voltage_v)

    def test_windows_reference_wins_and_replacement_clears_cached_reference(self):
        t = with_lenovo_design_reference(replace(self.t, design_voltage_mv=14800), [self.row], None)
        self.assertEqual(estimate_cell_group_voltage(t).series_groups, 4)
        self.assertNotIn('cached Lenovo', cell_group_voltage_label(t))
        changed = with_lenovo_design_reference(replace(t, name='LNV-NEW'), [self.row], None)
        self.assertIsNone(changed.lenovo_design_reference_mv)

    def test_home_meter_updates_hides_and_fits_at_minimum_width(self):
        root = tk.Tk()
        try:
            dashboard = Dashboard(root)
            dashboard.pack(fill='both', expand=True)
            t = with_lenovo_design_reference(self.t, [self.row], '21:00')
            dashboard.update_telemetry(t)
            gauge = dashboard.group_voltage_gauge
            dashboard.select_instrument(3)
            self.assertIn('GROUP VOLTAGE', dashboard.instrument_heading.cget('text'))
            self.assertIn('freshness unknown', dashboard.instrument_description.cget('text'))
            dashboard.copy_instrument()
            self.assertIn('3.987 V', root.clipboard_get())
            self.assertEqual(gauge.itemcget(gauge.value_text, 'text'), '3.987 V')
            self.assertIn('EST', gauge.itemcget(gauge.source_text, 'text'))
            self.assertIn('freshness unknown', dashboard.group_voltage_note.cget('text'))
            scale = display_scale(root)
            for width in (1000, 820):
                root.geometry(f'{round(width * scale)}x{round(900 * scale)}')
                root.update()
                for meter in (dashboard.charge_gauge, dashboard.health_gauge,
                              dashboard.voltage_gauge, gauge, dashboard.temperature_gauge):
                    self.assertTrue(meter.winfo_ismapped())
                    self.assertGreaterEqual(meter.winfo_rootx(), root.winfo_rootx())
                    self.assertLessEqual(meter.winfo_rootx() + meter.winfo_width(),
                                         root.winfo_rootx() + root.winfo_width())
            dashboard.update_telemetry(self.t)
            self.assertEqual(dashboard._selected_instrument, 3)
            self.assertIn('unavailable', dashboard.instrument_description.cget('text').lower())
            self.assertEqual(gauge.itemcget(gauge.pointer, 'state'), 'hidden')
            self.assertEqual(gauge.itemcget(gauge.value_text, 'text'), 'UNKNOWN')
            self.assertNotIn('3.987', dashboard.group_voltage_note.cget('text'))
            dashboard.select_instrument(0, True)
            root.update()
            dashboard.charge_gauge.focus_force()
            dashboard.charge_gauge.event_generate('<Right>')
            root.update()
            self.assertEqual(dashboard._selected_instrument, 1)
            self.assertEqual(root.focus_get(), dashboard.health_gauge)
            requested = []
            root.bind('<<BatteryInfoRequested>>', lambda _event: requested.append(True))
            dashboard.event_generate('<<BatteryInfoRequested>>', when='tail')
            root.update()
            self.assertEqual(requested, [True])
        finally:
            root.destroy()
