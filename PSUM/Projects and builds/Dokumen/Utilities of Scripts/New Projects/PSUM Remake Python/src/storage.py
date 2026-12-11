"""Project-local persistence; intentionally isolated from other PSUM editions."""
from dataclasses import asdict
from datetime import datetime, timezone, timedelta
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from .legacy_trend import saved_interval

ROOT = Path(__file__).resolve().parents[1]


class Store:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory else ROOT/'data'
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory/'psum.sqlite3'
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS history(time TEXT, key TEXT, full REAL, design REAL, health REAL, cycles INTEGER, charge REAL, source TEXT, PRIMARY KEY(time,key));
                CREATE TABLE IF NOT EXISTS calibration(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS errors(time TEXT, source TEXT, message TEXT);
            ''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def setting(self, key, default=None):
        with self.connect() as db:
            row = db.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key, value):
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)', (key, json.dumps(value)))

    def record(self, snapshot):
        if snapshot.demo:
            return
        interval = self.trend_interval()
        with self.connect() as db:
            for b in snapshot.batteries:
                last = db.execute('SELECT time FROM history WHERE key=? ORDER BY time DESC LIMIT 1', (b.key,)).fetchone()
                if last and (datetime.fromisoformat(snapshot.taken)-datetime.fromisoformat(last[0])).total_seconds() < interval:
                    continue
                db.execute('INSERT OR IGNORE INTO history VALUES (?,?,?,?,?,?,?,?)', (snapshot.taken,b.key,b.full,b.design,b.health,b.cycles,b.charge,b.source))
            for e in snapshot.errors:
                db.execute('INSERT INTO errors VALUES (?,?,?)', (snapshot.taken,e['source'],e['message']))
            db.execute('DELETE FROM errors WHERE rowid NOT IN (SELECT rowid FROM errors ORDER BY rowid DESC LIMIT 1000)')
            db.execute('DELETE FROM history WHERE time < ?', ((datetime.now(timezone.utc)-timedelta(days=1096)).isoformat(),))

    def history(self, key=None):
        with self.connect() as db:
            rows = db.execute('SELECT * FROM history'+(' WHERE key=?' if key else '')+' ORDER BY time', (key,) if key else ()).fetchall()
        return [dict(r) for r in rows]

    def trend_interval(self):
        return self.setting('trend_interval_seconds',None) or saved_interval() or 86400

    def errors(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM errors ORDER BY rowid DESC LIMIT 200')]

    def calibration(self, key):
        with self.connect() as db:
            row = db.execute('SELECT value FROM calibration WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else {}

    def save_calibration(self, key, value):
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO calibration VALUES (?,?)', (key,json.dumps(value)))


def update_calibration(battery, state, now=None):
    """Observation-only FCC validation; does not initiate a charge/discharge cycle."""
    from statistics import mean
    now = now or datetime.now(timezone.utc)
    s = dict(state)
    s.setdefault('observations', [])
    s.setdefault('failed_attempts', 0)
    if battery.full is None or battery.full <= 0:
        s.update(status='Unavailable', message='Valid full-charge capacity is unavailable.')
        return s
    previous = s.get('previous_fcc')
    s['current_fcc'] = battery.full
    change = 100*(battery.full-previous)/previous if previous else None
    s['change_percent'] = change
    if previous is None:
        s.update(status='Monitoring', message='Initial FCC baseline recorded.')
    elif s.get('status') != 'Validating' and abs(change) >= 5:
        last = max((s[k] for k in ('last_attempt','last_success') if s.get(k)),default=None)
        if last and (now-datetime.fromisoformat(last)).total_seconds() < 60*86400:
            s.update(status='Cooldown', message='Significant FCC change; 60-day observation cooldown is active.')
        else:
            s.update(status='Validating', last_attempt=now.isoformat(), observations=[], message='Significant FCC change; waiting for fully charged observations.')
            if s['failed_attempts'] >= 3:
                s['failed_attempts'] = 0
    if s.get('status') == 'Validating':
        obs = list(s['observations'])
        # Expire even when not fully charged: a stalled validation cannot run forever.
        expired = bool(obs and (now-datetime.fromisoformat(obs[0]['time'])).total_seconds() > 168*3600)
        if expired:
            s.update(status='Unstable', failed_attempts=s['failed_attempts']+1, message='Observation window exceeded 168 hours.')
        elif battery.charge is None or battery.charge < 100:
            s['message'] = 'Waiting for reported charge >=100%; no discharge or charge is commanded.'
        elif not obs or (now-datetime.fromisoformat(obs[-1]['time'])).total_seconds() >= 6*3600:
            obs.append({'time':now.isoformat(), 'fcc':battery.full, 'source':battery.source})
            s['observations'] = obs
            s['message'] = f'{len(obs)}/5 observations, at least 6 hours apart.'
            if len(obs) >= 5:
                values = [o['fcc'] for o in obs]
                variance = (max(values)-min(values))/mean(values)*100
                s['variance_percent'] = variance
                if variance <= 2:
                    s.update(status='Stable', last_success=now.isoformat(), failed_attempts=0, message='FCC readings stable within 2%; this does not prove physical calibration.')
                else:
                    s.update(status='Unstable', failed_attempts=s['failed_attempts']+1, message='FCC variance exceeded 2%.')
    s['previous_fcc'] = battery.full
    return s
