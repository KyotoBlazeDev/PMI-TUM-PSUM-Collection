import unittest
import tkinter as tk
import tempfile
from pathlib import Path
from unittest.mock import patch

from psum.battery.polling import polling_delay_ms, has_live_reading
from psum.battery.telemetry import BatteryTelemetry, WindowsBatteryProvider
from psum.gui.battery_info import detail_rows
from psum.gui.battery_info import BatteryInfo
from psum.gui.dashboard import Dashboard


class BatteryInfoPollingTests(unittest.TestCase):
    def test_render_copy_and_clear_previous_replacement_alert(self):
        root = tk.Tk()
        try:
            root.withdraw()
            dashboard = Dashboard(root)
            dashboard.pack(fill='both', expand=True)
            critical = BatteryTelemetry(design_capacity_mwh=50000, full_charge_capacity_mwh=10000)
            dashboard.update_telemetry(critical)
            self.assertTrue(any('CRITICAL BATTERY HEALTH' in text for text in dashboard.alert_messages()))
            uncertain = BatteryTelemetry(design_capacity_mwh=50000, full_charge_capacity_mwh=10000,
                                         remaining_capacity_mwh=12000)
            dashboard.update_telemetry(uncertain)
            self.assertFalse(any('CRITICAL' in text for text in dashboard.alert_messages()))
            dialog = BatteryInfo(root, uncertain, '12:34:56')
            root.update()
            self.assertEqual(len(dialog.table.get_children()), len(detail_rows(uncertain)))
            dialog.copy_all()
            copied = root.clipboard_get()
            self.assertIn('Uncertain', copied)
            self.assertIn('12:34:56', copied)
            self.assertNotIn('device_id', copied)
        finally:
            root.destroy()

    def test_main_window_result_backoff_and_success_reset(self):
        from psum.gui.main_window import MainWindow
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder, \
             patch('psum.gui.main_window.database_path', return_value=Path(folder) / 'smoke.sqlite3'), \
             patch('psum.gui.main_window.WindowsBatteryProvider') as provider, \
             patch('psum.gui.main_window.LenovoBatteryProvider') as lenovo:
            provider.return_value.read.return_value = BatteryTelemetry()
            lenovo.return_value.read.return_value = []
            window = MainWindow()
            try:
                window.withdraw()
                window.after(400, window.quit)
                window.mainloop()
                self.assertEqual(window._poll_failures, 1)
                self.assertIsNone(window._last_updated)
                window._results.put((BatteryTelemetry(charge_percent=50, ac_connected=False), None))
                window._collect_result()
                self.assertEqual(window._poll_failures, 0)
                self.assertIsNotNone(window._last_updated)
                self.assertEqual(len(window._mode_buttons), 5)
                self.assertEqual(len(window._notebook.tabs()), 5)
                for index in range(5):
                    window._notebook.select(index)
                    window.update()
                window._display_brightness.set(50)
                window._apply_cockpit_brightness()
                window._panel_brightness.set(50)
                window._apply_cockpit_brightness()
                window._auto_inhibit.set(True)
                window._change_inhibit()
                self.assertIsNone(window._refresh_job)
                window._auto_inhibit.set(False)
                window._change_inhibit()
                self.assertIsNotNone(window._refresh_job)
                window._show_instruments()
                count = provider.return_value.read.call_count
                window.open_teletext()
                original = window._teletext
                window.open_teletext()
                self.assertIs(window._teletext, original)
                original.choose(102)
                window.update()
                self.assertEqual(provider.return_value.read.call_count, count)
                window._update_teletext('READ FAILED / PREVIOUS DATA')
                original.destroy()
                window.open_teletext()
                self.assertEqual(window._teletext.read_state, 'READ FAILED / PREVIOUS DATA')
                window._results.put((BatteryTelemetry(charge_percent=60), None))
                window._collect_result()
                self.assertEqual(window._teletext.telemetry.charge_percent, 60)
                self.assertEqual(window._teletext.read_state, 'CURRENT READING')
                window.open_battery_info()
                window.update()
            finally:
                window._close()

    def test_backoff_minimized_and_user_interval(self):
        self.assertEqual([polling_delay_ms(10000, False, n) for n in range(5)],
                         [10000, 20000, 40000, 60000, 60000])
        self.assertEqual(polling_delay_ms(10000, True, 0), 30000)
        self.assertEqual(polling_delay_ms(300000, True, 2), 300000)
        self.assertFalse(has_live_reading(BatteryTelemetry(design_capacity_mwh=40000)))
        self.assertTrue(has_live_reading(BatteryTelemetry(charge_percent=0)))
        self.assertTrue(has_live_reading(BatteryTelemetry(ac_connected=False)))

    def test_details_preserve_warning_low_and_uncertainty(self):
        rows = {name: (value, source) for name, value, source in detail_rows(BatteryTelemetry(
            design_capacity_mwh=50000, full_charge_capacity_mwh=40000,
            remaining_capacity_mwh=45000, default_alert1_mwh=1000, default_alert2_mwh=2000))}
        self.assertEqual(rows['Capacity health'][0], 'Uncertain')
        self.assertEqual(rows['Capacity wear'][0], 'Unavailable')
        self.assertTrue(rows['Warning energy level'][0].startswith('2000 mWh'))
        self.assertTrue(rows['Low energy level'][0].startswith('1000 mWh'))
        self.assertEqual(rows['Firmware'][0], 'Unavailable')

    def test_static_fields_and_relative_units(self):
        def runner(script):
            if 'BatteryStaticData' in script:
                return '{"DesignedCapacity":50000,"DeviceName":"Pack","Chemistry":1313818956,"DefaultAlert1":0,"DefaultAlert2":2000,"Capabilities":1073741824}'
            if 'BatteryFullChargedCapacity' in script:
                return '{"FullChargedCapacity":40000}'
            if 'BatteryStatus' in script:
                return '{"RemainingCapacity":0}'
            return '{}'
        with patch('psum.battery.telemetry.read_battery_profiles', return_value=[]):
            t = WindowsBatteryProvider(runner).read()
        self.assertTrue(t.relative_capacity_units)
        self.assertEqual(t.device_name, 'Pack')
        self.assertEqual(t.chemistry, 'Lithium-ion')
        for value in (t.design_capacity_mwh, t.full_charge_capacity_mwh,
                      t.remaining_capacity_mwh, t.default_alert1_mwh, t.default_alert2_mwh):
            self.assertIsNone(value)


if __name__ == '__main__':
    unittest.main()
