import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.models import Battery, number, count, cycles, capacity, temperature
from src.analysis import classify, thermal, reliability, age_estimate, readiness
from src.providers import normalize, demo_snapshot
from src.storage import Store, update_calibration
from src.actions import validate_thresholds, thresholds, version, export_report


class NumericTests(unittest.TestCase):
    def test_invalid_numbers(self):
        for value in (None,'NaN','Infinity','1.2.3','--5','Unavailable',True):
            self.assertIsNone(number(value))
        self.assertEqual(number('0'),0)
        self.assertEqual(number('-5 C'),-5)

    def test_units(self):
        self.assertEqual(capacity('39,96Wh'),39960)
        self.assertEqual(capacity('39960mWh'),39960)
        self.assertIsNone(capacity(4294967295))
        self.assertEqual(temperature('285'),28.5)
        self.assertEqual(temperature('28,5 C'),28.5)
        self.assertEqual(temperature('-5 C'),-5)

    def test_cycles_not_concatenated(self):
        self.assertEqual(cycles('Battery 0: 210 Battery 1: 95'),{0:210,1:95})
        self.assertEqual(cycles('-1'),{})
        self.assertIsNone(count('1.5'))


class AnalysisTests(unittest.TestCase):
    def battery(self,h,**kwargs):
        return Battery('test','fixture',design=100,full=h,**kwargs)

    def test_classification_boundaries(self):
        for h,label in [(0,'Critical'),(19.99,'Critical'),(20,'Poor'),(39.99,'Poor'),(40,'Fair'),(59.99,'Fair'),(60,'Warning'),(79.99,'Warning'),(80,'Good')]:
            with self.subTest(h=h):
                self.assertEqual(classify(self.battery(h))['label'],label)
        self.assertEqual(classify(self.battery(74,cycles=501))['label'],'Fair')
        self.assertEqual(classify(self.battery(59,cycles=1001))['label'],'Poor')
        self.assertEqual(classify(self.battery(90,cycles=1501))['label'],'Critical')
        self.assertEqual(classify(self.battery(90,status='Error'))['label'],'Critical')

    def test_missing_health_not_failure(self):
        self.assertEqual(classify(Battery('x','test'))['label'],'Unknown')
        self.assertIsNone(reliability(Battery('x','test'))['score'])
        self.assertIsNone(self.battery(float('nan')).health)

    def test_lenovo_idle_and_unknown_status_are_not_faults(self):
        for status in ('NoActivity','No Activity','Idle','FullyCharged','VendorSpecificState','NoError','No Error','No Failure'):
            with self.subTest(status=status):
                self.assertEqual(classify(self.battery(100,cycles=63,status=status))['label'],'Good')
        self.assertEqual(classify(Battery('x','fixture',status='Failed'))['label'],'Critical')
        for status in ('Pred Fail','NonRecover'):
            self.assertEqual(classify(Battery('x','fixture',status=status))['label'],'Critical')

    def test_screenshot_reading(self):
        data = {'lenovo_battery':[{'BatteryID':'1','DesignCapacity':'39,96Wh','FullChargeCapacity':'39,96Wh','CycleCount':63,'Status':'NoActivity','BatteryHealth':'Green'}]}
        b = normalize(data)[0]
        self.assertEqual(b.name,'Battery 1')
        self.assertEqual(b.health,100)
        self.assertEqual(classify(b)['label'],'Good')

    def test_thermal_boundaries(self):
        for t,label in [(14.9,'Cold Alert'),(15,'Cool'),(40,'Cool'),(41,'Warm'),(51,'Elevated'),(60,'Elevated'),(60.1,'Critical'),(None,'Unavailable')]:
            self.assertEqual(thermal(t),label)

    def test_age_zero_cycles_and_flat_history(self):
        b = self.battery(80,cycles=0)
        h = [{'key':'test','time':'2026-01-01T00:00:00+00:00','health':80},{'key':'test','time':'2026-04-01T00:00:00+00:00','health':81}]
        result = age_estimate(b,h)
        self.assertEqual(result['methods']['Cycle model (250/year)'],0)
        self.assertIsNotNone(result['observed_history_years_lower_bound'])
        self.assertNotIn('Observed endpoint slope',result['methods'])


class ProviderTests(unittest.TestCase):
    def test_reordered_acpi_and_zero_remaining(self):
        data = {'static':[{'InstanceName':'B','DesignedCapacity':200},{'InstanceName':'A','DesignedCapacity':100}], 'full':[{'InstanceName':'A','FullChargedCapacity':80},{'InstanceName':'B','FullChargedCapacity':100}], 'status':[{'InstanceName':'A','RemainingCapacity':0}]}
        result = normalize(data)
        a = next(b for b in result if b.name == 'A')
        b = next(b for b in result if b.name == 'B')
        self.assertEqual(a.health,80)
        self.assertEqual(b.health,50)
        self.assertEqual(a.charge,0)

    def test_no_index_join_for_unidentified_instances(self):
        data = {'static':[{'DesignedCapacity':100}], 'full':[{'FullChargedCapacity':80}]}
        self.assertEqual(normalize(data),[])

    def test_relative_capacity_is_unavailable(self):
        data = {'static':[{'InstanceName':'A','DesignedCapacity':100,'Capabilities':0x40000000}], 'full':[{'InstanceName':'A','FullChargedCapacity':80}]}
        self.assertIsNone(normalize(data)[0].health)


class CalibrationTests(unittest.TestCase):
    def test_spacing_cooldown_stability(self):
        now = datetime(2026,1,1,tzinfo=timezone.utc)
        b = Battery('x','fixture',full=100,charge=100)
        s = update_calibration(b,{},now)
        b.full = 110
        s = update_calibration(b,s,now+timedelta(hours=1))
        self.assertEqual(s['status'],'Validating')
        self.assertEqual(len(s['observations']),1)
        s = update_calibration(b,s,now+timedelta(hours=2))
        self.assertEqual(len(s['observations']),1)
        for hour in (7,13,19,25):
            s = update_calibration(b,s,now+timedelta(hours=hour))
        self.assertEqual(s['status'],'Stable')
        b.full = 120
        s = update_calibration(b,s,now+timedelta(days=2))
        self.assertEqual(s['status'],'Cooldown')

    def test_expiry_even_when_charge_missing(self):
        now = datetime(2026,1,1,tzinfo=timezone.utc)
        b = Battery('x','fixture',full=110,charge=None)
        s = {'status':'Validating','previous_fcc':110,'observations':[{'time':now.isoformat(),'fcc':110}]}
        result = update_calibration(b,s,now+timedelta(hours=169))
        self.assertEqual(result['status'],'Unstable')


class StorageActionsTests(unittest.TestCase):
    def test_settings_history_demo_and_export(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'data') as tmp:
            store = Store(tmp)
            demo = demo_snapshot()
            store.record(demo)
            self.assertEqual(store.history(),[])
            demo.demo = False
            store.record(demo)
            store.record(demo)
            self.assertEqual(len(store.history()),1)
            store.set_setting('mode','Engineer')
            self.assertEqual(Store(tmp).setting('mode'),'Engineer')
            target = Path(tmp)/'report.json'
            export_report(target,demo,store)
            self.assertEqual(json.loads(target.read_text('utf-8'))['application'],'PSUM Python Tkinter')

    def test_threshold_validation(self):
        for a,b in [(0,80),(80,80),(90,40),(40,101),(True,80),(40.0,80)]:
            with self.assertRaises(ValueError):
                validate_thresholds(a,b)
        validate_thresholds(1,100)
        result = thresholds([{'CurrentSetting':'BatteryChargeThresholdStart,40'},{'CurrentSetting':'OtherChargeStart,50'},{'CurrentSetting':'BatteryChargeThresholdStop,80'}])
        self.assertTrue(result['start']['ambiguous'])
        self.assertEqual(result['stop']['value'],80)

    def test_version_comparison(self):
        self.assertGreater(version('R1KET50W (1.10 )'),version('1.9'))
        self.assertIsNone(version('Unknown'))


if __name__ == '__main__':
    unittest.main()
