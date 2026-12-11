import unittest

from src.models import Battery, Snapshot
from src.providers import normalize
from src.views import battery_sections, comprehensive_sections
from gui.app import PAGES


class RemakeTests(unittest.TestCase):
    def test_original_menu_titles_and_order(self):
        self.assertEqual([title for _,title in PAGES[0][1]],['Battery Overview','Comprehensive Battery Analysis','Memory Info','Warranty Info','Export Report','Deployment Readiness','BIOS Update Check'])
        self.assertEqual([title for _,title in PAGES[1][1]],['Battery Static Data','Lenovo Battery Cycles','Full Charge Capacity','Battery Age Estimation','Battery Charge Threshold','Battery Calibration Policy','CDRT Odometer','Diagnostic Info','Error Log Viewer','Battery Reliability','Battery Health Trend','About','PSUM Health Score','Calibration Monitor Schedule'])

    def test_battery_information_retains_original_sections_and_charge_fields(self):
        b = Battery('a','root/Lenovo:Lenovo_Battery',raw={'RemainingCapacity':'24Wh','RemainingPercentage':'60%','RemainingTime':'2:00','ChargeCompletionTime':'null','Adapter':'65W AC','FirmwareVersion':'FFFF'})
        sections = battery_sections(b)
        self.assertEqual([name for name,_ in sections],['Identity','Health','Charge State','Electrical','Classification'])
        self.assertEqual(dict(sections)['Charge State']['Remaining Time'],'2:00')
        self.assertEqual(dict(sections)['Charge State']['Remaining Percentage'],'60%')
        self.assertIsNone(dict(sections)['Identity']['Firmware Version'])

    def test_comprehensive_uses_acpi_even_when_overview_prefers_lenovo(self):
        s = Snapshot()
        s.data = {'lenovo_battery':[{'BatteryID':'1','DesignCapacity':'50Wh','FullChargeCapacity':'50Wh'}],
                  'static':[{'InstanceName':'pack','DesignedCapacity':50000}],
                  'full':[{'InstanceName':'pack','FullChargedCapacity':35000}],
                  'odometer':[{'Battery_cycles':'Battery 0: 63','Shock_events':0,'Thermal_events':0}]}
        self.assertEqual(normalize(s.data)[0].health,100)
        sections = comprehensive_sections(s)
        self.assertEqual(sections[0][0],'Lenovo EC Data')
        self.assertEqual(sections[1][0],'ACPI Battery Capacity Data')
        self.assertEqual(sections[1][1]['Health Percentage'],70)
        self.assertEqual(sections[1][2],'root/wmi:ACPI')

    def test_comprehensive_windows_fallback(self):
        s = Snapshot(data={'win_battery':[{'DeviceID':'a','EstimatedChargeRemaining':30,'Status':'OK'}]})
        self.assertEqual(comprehensive_sections(s)[1][0],'Windows Battery (Fallback)')
        self.assertEqual(comprehensive_sections(s)[1][1]['Charge Remaining (%)'],30)

    def test_invalid_lenovo_capacity_does_not_silently_switch_overview_source(self):
        data = {'lenovo_battery':[{'BatteryID':'1','DesignCapacity':'Unavailable','FullChargeCapacity':'Unavailable'}],
                'static':[{'InstanceName':'a','DesignedCapacity':100}], 'full':[{'InstanceName':'a','FullChargedCapacity':100}]}
        b = normalize(data)[0]
        self.assertEqual(b.source,'root/Lenovo:Lenovo_Battery')
        self.assertIsNone(b.health)
