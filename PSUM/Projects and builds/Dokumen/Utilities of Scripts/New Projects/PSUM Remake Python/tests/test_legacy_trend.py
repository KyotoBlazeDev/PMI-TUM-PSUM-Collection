import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from src.legacy_trend import read_original, analysis_segment, saved_interval, save_interval, parse_interval
from src.details import trend_summary

ROOT = Path(__file__).resolve().parents[1]


class OriginalTrendTests(unittest.TestCase):
    def fixture(self,path):
        # Deliberately reordered headers; locale decimal commas remain quoted CSV.
        fields = ['Event','CycleCount','HealthPct','DesignCapacity','FullCharge','BatteryID','BatteryIndex','Timestamp','Manufacturer']
        rows = [
            ['',165,'100',39960,39960,'1',0,'2026-05-05 21.02.04','Old source'],
            ['Battery changed',165,'99,5',39960,39760,'1',0,'2026-06-07 21.03.04','Old source'],
            ['',415,'80,78',45730,36940,'1',0,'2026-09-20 18.22.09','Prior source'],
            ['Battery changed',3,'100',39960,39960,'1',0,'2026-09-27 07.31.09','SANYO'],
            ['',63,'100',39960,39960,'1',0,'2026-10-20 10.55.05','SANYO'],
        ]
        with (path/'battery_trend.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            writer.writerows(rows)
        (path/'config.json').write_text(json.dumps({'TrendLogInterval':'09:00:00','Unrelated':True}),encoding='utf-8')

    def test_existing_csv_read_only_and_original_interval(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'data') as temp:
            directory = Path(temp)
            self.fixture(directory)
            path = directory/'battery_trend.csv'
            before = hashlib.sha256(path.read_bytes()).digest()
            result = read_original(directory)
            self.assertEqual(result['status'],'Available')
            self.assertEqual(result['interval_seconds'],32400)
            self.assertEqual(result['groups']['original-index:0'][1]['health'],99.5)
            self.assertEqual(result['groups']['original-index:0'][1]['event'],'Battery changed')
            self.assertEqual(before,hashlib.sha256(path.read_bytes()).digest())

    def test_replacement_observation_included_and_legacy_event_ignored(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'data') as temp:
            directory = Path(temp)
            self.fixture(directory)
            rows = read_original(directory)['groups']['original-index:0']
            selected,notes = analysis_segment(rows)
            self.assertEqual(len(rows),5)
            self.assertEqual(len(selected),2)
            self.assertEqual(notes['Battery change detected'],'2026-09-27 07.31.09')
            self.assertEqual(notes['Ignored legacy change events'],['2026-06-07 21.03.04'])
            summary = trend_summary(selected,'original-index:0')
            self.assertGreater(summary['span_days'],23)
            self.assertIsNone(summary['projected_days_to_80_percent'])

    def test_interval_update_preserves_unrelated_config_and_csv(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'data') as temp:
            directory = Path(temp)
            self.fixture(directory)
            before = (directory/'battery_trend.csv').read_bytes()
            save_interval(43200,directory)
            self.assertEqual(saved_interval(directory),43200)
            self.assertTrue(json.loads((directory/'config.json').read_text())['Unrelated'])
            self.assertEqual(before,(directory/'battery_trend.csv').read_bytes())
            (directory/'config.json').write_text('broken')
            with self.assertRaises(ValueError):
                save_interval(43200,directory)
            self.assertEqual((directory/'config.json').read_text(),'broken')

    def test_missing_corrupt_and_timespan(self):
        self.assertEqual(parse_interval('1.09:00:00'),118800)
        self.assertIsNone(parse_interval('09:99:00'))
        with tempfile.TemporaryDirectory(dir=ROOT/'data') as temp:
            directory = Path(temp)
            self.assertEqual(read_original(directory)['status'],'Not found')
            (directory/'battery_trend.csv').write_text('bad,headers\n1,2\n')
            self.assertEqual(read_original(directory)['status'],'Unavailable')
