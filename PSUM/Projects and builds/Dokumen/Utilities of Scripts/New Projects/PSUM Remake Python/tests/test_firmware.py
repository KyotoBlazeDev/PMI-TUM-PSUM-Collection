"""Firmware sequencing tests use COM fakes exclusively; no hardware calls."""
import sys
import types
import unittest
from unittest.mock import patch
from src.actions import set_thresholds


class Properties:
    def __init__(self, code=None):
        self.cell = types.SimpleNamespace(Value=code)
    def Item(self, name):
        return self.cell


class FakeObject:
    def __init__(self, calls, fail_at=None):
        self.calls = calls
        self.fail_at = fail_at
        self.Methods_ = self
    def Item(self, name):
        return types.SimpleNamespace(InParameters=types.SimpleNamespace(SpawnInstance_=lambda:types.SimpleNamespace(Properties_=Properties())))
    def ExecMethod_(self, method, args):
        self.calls.append((method,args.Properties_.cell.Value))
        return types.SimpleNamespace(Properties_=Properties('Access Denied' if len(self.calls) == self.fail_at else 'Success'))


class FakeWmi:
    def __init__(self, fail_at=None, ambiguous=False):
        self.calls = []
        self.obj = FakeObject(self.calls,fail_at)
        self.ambiguous = ambiguous
    def query(self, namespace, classname):
        rows = [{'CurrentSetting':'BatteryChargeThresholdStart,40'},{'CurrentSetting':'BatteryChargeThresholdStop,80'}]
        return rows+[{'CurrentSetting':'OtherChargeStart,45'}] if self.ambiguous else rows
    def connection(self, namespace):
        return self
    def ExecQuery(self, query):
        return [self.obj]


class FirmwareTests(unittest.TestCase):
    def context(self):
        return patch.dict(sys.modules,{'pythoncom':types.SimpleNamespace(CoInitialize=lambda:None,CoUninitialize=lambda:None)})

    def test_pair_staged_before_single_commit(self):
        wmi = FakeWmi()
        with self.context():
            result = set_thresholds(35,85,wmi=wmi)
        self.assertEqual(wmi.calls,[('SetBiosSetting','BatteryChargeThresholdStart,35'),('SetBiosSetting','BatteryChargeThresholdStop,85'),('SaveBiosSettings','')])
        self.assertIn('readback',result)

    def test_failed_second_stage_never_commits(self):
        wmi = FakeWmi(fail_at=2)
        with self.context(), self.assertRaises(RuntimeError):
            set_thresholds(35,85,wmi=wmi)
        self.assertEqual(len(wmi.calls),2)
        self.assertTrue(all(method != 'SaveBiosSettings' for method,_ in wmi.calls))

    def test_ambiguous_keys_never_write(self):
        wmi = FakeWmi(ambiguous=True)
        with self.context(), self.assertRaises(RuntimeError):
            set_thresholds(35,85,wmi=wmi)
        self.assertEqual(wmi.calls,[])

    def test_unchanged_values_never_write(self):
        wmi = FakeWmi()
        with self.context():
            result = set_thresholds(40,80,wmi=wmi)
        self.assertEqual(wmi.calls,[])
        self.assertIn('No changes',result['result'])

    def test_only_changed_setting_is_staged(self):
        wmi = FakeWmi()
        with self.context():
            set_thresholds(40,85,wmi=wmi)
        self.assertEqual(wmi.calls,[('SetBiosSetting','BatteryChargeThresholdStop,85'),('SaveBiosSettings','')])


if __name__ == '__main__':
    unittest.main()
