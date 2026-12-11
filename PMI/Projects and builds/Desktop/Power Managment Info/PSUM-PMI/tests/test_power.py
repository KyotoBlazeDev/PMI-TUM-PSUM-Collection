import sys
import uuid
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from main import decode_status, read_json, write_json, capacity


class PowerTests(unittest.TestCase):
    def test_charging(self):
        result = decode_status(1, 8, 75, 0xFFFFFFFF)
        self.assertEqual(result['state'], 'Charging')
        self.assertEqual(result['percent'], 75)
        self.assertIsNone(result['seconds'])

    def test_absent_and_unknown(self):
        absent = decode_status(1, 128, 255, 0xFFFFFFFF)
        self.assertEqual(absent['state'], 'No battery')
        self.assertIsNone(absent['percent'])
        unknown = decode_status(255, 255, 255, 0xFFFFFFFF)
        self.assertEqual(unknown['state'], 'Unknown')
        self.assertIsNone(unknown['present'])

    def test_low_critical_and_ac(self):
        self.assertEqual(decode_status(0, 2, 12, 600)['state'], 'Low')
        self.assertEqual(decode_status(0, 6, 3, 60)['state'], 'Critical')
        self.assertEqual(decode_status(1, 1, 100, 0xFFFFFFFF)['state'], 'AC power')
        self.assertEqual(decode_status(0, 1, 85, 900)['state'], 'Discharging')

    def test_local_storage(self):
        folder = Path(__file__).resolve().parent / ('storage-' + uuid.uuid4().hex)
        path = folder / 'timeline.json'
        try:
            self.assertEqual(read_json(path, []), [])
            write_json(path, [{'percent': 50}])
            self.assertEqual(read_json(path, []), [{'percent': 50}])
            path.write_text('invalid', encoding='utf-8')
            self.assertEqual(read_json(path, []), [])
        finally:
            path.unlink(missing_ok=True)
            path.with_suffix('.tmp').unlink(missing_ok=True)
            if folder.exists():
                folder.rmdir()

    def test_charging_is_separate_from_source_and_warning(self):
        self.assertEqual(decode_status(1, 1, 80, 0xFFFFFFFF)['charging'],
                         'Plugged in, not charging')
        low = decode_status(0, 2, 12, 600)
        self.assertEqual(low['state'], 'Low')
        self.assertEqual(low['charging'], 'Discharging')
        self.assertEqual(decode_status(1, 10, 12, 0xFFFFFFFF)['charging'], 'Charging')
        self.assertEqual(decode_status(255, 255, 255, 0xFFFFFFFF)['charging'], 'Unavailable')
        absent = decode_status(1, 128, 50, 600)
        self.assertEqual(absent['charging'], 'No battery installed')
        self.assertIsNone(absent['percent'])
        self.assertIsNone(absent['seconds'])
        self.assertEqual(decode_status(0, 0, 0, 0)['percent'], 0)

    def test_missing_capacity(self):
        self.assertEqual(capacity(0), 'Not reported')
        self.assertEqual(capacity(None), 'Not reported')
        self.assertEqual(capacity(42000), '42,000 mWh')


if __name__ == '__main__':
    unittest.main()
