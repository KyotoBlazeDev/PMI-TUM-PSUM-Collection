import sys
import types
import unittest
from unittest.mock import patch

from psum.battery.vantage_policy import PREFIX, read_vantage_battery_policy


class VantagePolicyTests(unittest.TestCase):
    def test_reads_current_registry_values_each_time(self) -> None:
        values = {PREFIX: 1, PREFIX + ".scheduletype": 0,
                  PREFIX + ".scheduleday": 0, PREFIX + ".scheduletime": "03:15:00"}

        class Key:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return None

        def query(_key, name):
            if name not in values:
                raise FileNotFoundError(name)
            return values[name], 1

        registry = types.SimpleNamespace(HKEY_LOCAL_MACHINE=1, OpenKey=lambda *_: Key(), QueryValueEx=query)
        with patch.dict(sys.modules, {"winreg": registry}):
            self.assertIn("daily at 03:15:00", read_vantage_battery_policy().display())
            values[PREFIX + ".scheduletime"] = "04:30:00"
            self.assertIn("04:30:00", read_vantage_battery_policy().display())
            values[PREFIX] = 0
            self.assertIn("disabled", read_vantage_battery_policy().display())


if __name__ == "__main__":
    unittest.main()
