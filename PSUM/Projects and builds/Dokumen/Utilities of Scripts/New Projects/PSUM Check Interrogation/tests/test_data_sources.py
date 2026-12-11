import unittest

from psum.gui.data_sources import _fru, _rate, _volts, _wh


class DataSourceFormattingTests(unittest.TestCase):
    def test_formats_windows_battery_units(self) -> None:
        self.assertEqual(_wh(25750), "25.75 Wh")
        self.assertEqual(_volts(11764), "11.76 V")
        self.assertEqual(_rate(-12500), "12.50 W (discharge)")

    def test_extracts_lenovo_fru_from_battery_name(self) -> None:
        self.assertEqual(_fru("LNV-5B10W13897"), "5B10W13897")
