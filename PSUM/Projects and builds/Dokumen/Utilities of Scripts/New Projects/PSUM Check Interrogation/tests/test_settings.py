import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
import tkinter as tk

from psum.battery.thresholds import ChargeThresholds
from psum.checkin.storage import CheckInStorage
from psum.gui.settings import SettingsDialog


class SettingsTests(unittest.TestCase):
    def test_preferences_persist_together(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            path = Path(folder) / "settings.sqlite3"
            storage = CheckInStorage(path)
            storage.set_settings({"refresh_interval_seconds": "60", "launch_reminders": "1",
                                  "threshold_start": "35", "threshold_stop": "85"})
            reopened = CheckInStorage(path)
            self.assertEqual(reopened.get_setting("refresh_interval_seconds"), "60")
            self.assertEqual(reopened.get_setting("launch_reminders"), "1")
            self.assertEqual(reopened.get_setting("threshold_stop"), "85")
            storage.set_setting("threshold_stop", "90")
            self.assertEqual(reopened.get_setting("threshold_stop"), "90")

    def test_dialog_validates_saves_and_cancels(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        root.withdraw()
        callback = Mock()
        def dialog():
            return SettingsDialog(root, {"10 sec": 10000, "1 min": 60000}, "10 sec",
                                  False, ChargeThresholds(), Path("test.sqlite3"),
                                  callback, Mock(), Mock())
        try:
            window = dialog()
            window.start.set("85")
            window.stop.set("35")
            window.save()
            callback.assert_not_called()
            self.assertTrue(window.winfo_exists())
            self.assertTrue(window.error.get())
            window.start.set("35")
            window.stop.set("85")
            window.interval.set("1 min")
            window.reminders.set(True)
            window.save()
            callback.assert_called_once_with("1 min", True, ChargeThresholds(35, 85), "PSUM cockpit")
            callback.reset_mock()
            window = dialog()
            window.interval.set("1 min")
            window.destroy()
            callback.assert_not_called()
        finally:
            root.destroy()
