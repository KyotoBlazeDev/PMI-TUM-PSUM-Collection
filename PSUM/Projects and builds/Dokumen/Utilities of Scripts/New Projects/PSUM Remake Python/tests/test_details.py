from datetime import datetime, timezone, timedelta
import unittest

from src.details import battery_details, snapshot_age, threshold_diagnostics, trend_summary
from src.models import Battery, Snapshot
from src.providers import normalize


class DetailsTests(unittest.TestCase):
    def test_snapshot_age_does_not_imply_ec_freshness(self):
        now = datetime(2026,10,20,tzinfo=timezone.utc)
        self.assertEqual(snapshot_age((now-timedelta(hours=12)).isoformat(),now)['state'],'RECENT')
        self.assertEqual(snapshot_age((now-timedelta(hours=12,seconds=1)).isoformat(),now)['state'],'STALE')
        for stamp in ('bad',None,'2026-10-19', (now+timedelta(hours=1)).isoformat()):
            self.assertEqual(snapshot_age(stamp,now)['state'],'UNKNOWN')

    def test_lenovo_original_fields_remain_accessible(self):
        b = Battery('x','root/Lenovo:Lenovo_Battery',raw={'BatteryHealth':'Green','Condition':'Good','Voltage':'11,5V','Wattage':'-5 W','FRUPartNumber':'example','Firmware':'v2'})
        details = battery_details(b)
        self.assertEqual(details['Voltage'],'11,5V')
        self.assertEqual(details['Wattage'],'-5 W')
        self.assertEqual(details['FirmwareVersion'],'v2')
        self.assertIsNone(details['FirstUseDate'])

    def test_threshold_cached_flags_are_not_live_enforcement(self):
        s = Snapshot()
        s.providers['bios_settings'] = {'status':'Unavailable','reason':'Access denied'}
        s.data['registry'] = [{'path':'HKLM/test/pack','values':{'ChargeStartControl':1,'ChargeStartPercentage':40,'ChargeStopPercentage':80}}]
        result = threshold_diagnostics(s)
        self.assertEqual(result['BIOS WMI reason'],'Access denied')
        self.assertEqual(result['Cached threshold profiles'][0]['state'],'Enabled flag cached')
        self.assertIn('not proof',result['Cached threshold profiles'][0]['freshness'])

    def history(self,healths,spacing=7):
        start = datetime(2026,1,1,tzinfo=timezone.utc)
        return [{'key':'x','time':(start+timedelta(days=i*spacing)).isoformat(),'health':h} for i,h in enumerate(healths)]

    def test_trend_regression_and_identity_filter(self):
        rows = self.history([100,99,98,97,96])
        rows += [{'key':'different','time':'2026-01-01T00:00:00+00:00','health':10}]
        result = trend_summary(rows,'x')
        self.assertEqual(result['observations'],5)
        self.assertEqual(result['r_squared'],1)
        self.assertEqual(result['projected_days_to_80_percent'],112)

    def test_short_flat_or_relearning_history_does_not_project(self):
        for rows in (self.history([100,99]),self.history([95]*5),self.history([90,89,95,94,93]),self.history([100,99,98,97,96],spacing=.1)):
            self.assertIsNone(trend_summary(rows,'x')['projected_days_to_80_percent'])
        self.assertTrue(trend_summary(self.history([90,89,95,94,93]),'x')['upward_jump_observed'])
        self.assertEqual(trend_summary([{'key':'x','time':'bad','health':90}],'x')['observations'],0)

    def test_win32_fallback_uses_capacities_and_activity_not_failure(self):
        b = normalize({'win_battery':[{'DeviceID':'a','DesignCapacity':50000,'FullChargeCapacity':40000,'EstimatedChargeRemaining':0,'BatteryStatus':5,'Status':'OK'}]})[0]
        self.assertEqual(b.health,80)
        self.assertEqual(b.charge,0)
        self.assertEqual(battery_details(b)['BatteryStatus meaning'],'Critical charge')
        self.assertEqual(b.status,'OK')
        b = normalize({'win_battery':[{'DeviceID':'a','DesignCapacity':0,'FullChargeCapacity':0,'EstimatedChargeRemaining':101}]})[0]
        self.assertIsNone(b.health)
        self.assertIsNone(b.charge)
