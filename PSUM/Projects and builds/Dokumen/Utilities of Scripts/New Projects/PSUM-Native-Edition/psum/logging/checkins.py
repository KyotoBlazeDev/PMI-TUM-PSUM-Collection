"""Manual check-ins interoperable with PSUM Check Python and WinUI."""

import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime
from uuid import uuid4

from psum.analysis.health import analyze_health
from psum.logging.check_settings import check_database_path


def identity_description(battery):
    """Explain the hash without attributing current metadata to old records."""
    if battery is None:
        return "Current Windows manufacturer: unavailable."
    static = battery.raw_windows.get("BatteryStaticData", {})
    manufacturer = static.get("ManufactureName") if isinstance(static, dict) else None
    return f"Current Windows manufacturer: {str(manufacturer).strip() if manufacturer else 'unavailable'}."


def battery_identity(battery):
    """Match Check's ManufactureName|Name|DeviceID hash from Windows rows."""
    win32 = battery.raw_windows.get("Win32_Battery", {})
    static = battery.raw_windows.get("BatteryStaticData", {})
    if not isinstance(win32, dict) or not isinstance(static, dict):
        raise ValueError("Per-battery Windows identity is unavailable.")
    def text(value):
        return str(value).strip() if value is not None and str(value).strip() else None
    device = text(win32.get("DeviceID"))
    if not device:
        raise ValueError("Windows DeviceID is unavailable; check-in cannot be assigned to a battery.")
    values = (text(static.get("ManufactureName")), text(win32.get("Name")), device)
    return hashlib.sha256("|".join(value or "unknown" for value in values).encode("utf-8")).hexdigest()[:16]


def check_state(battery):
    if battery.charging and battery.discharging:
        return "Unknown"
    if battery.charging is True:
        return "Charging"
    if battery.power_online is True and battery.remaining_percentage == 100:
        return "Full"
    if battery.power_online is True and battery.charging is False:
        return "Idle"
    if battery.power_online is False:
        return "Discharging"
    return "Unknown"


class CheckInStore:
    def __init__(self, path=None):
        self.path = path if path is not None else check_database_path()

    def _initialize(self, conn):
        conn.execute("""CREATE TABLE IF NOT EXISTS checkins (
            id INTEGER PRIMARY KEY AUTOINCREMENT, recorded_at TEXT NOT NULL,
            battery_id TEXT NOT NULL, charge_percent INTEGER, state TEXT NOT NULL,
            health_percent REAL, cycle_count INTEGER, note TEXT NOT NULL DEFAULT '',
            evidence_id TEXT)""")
        columns = {row[1] for row in conn.execute("PRAGMA table_info(checkins)")}
        if "evidence_id" not in columns:
            conn.execute("ALTER TABLE checkins ADD COLUMN evidence_id TEXT")
        for row in conn.execute("SELECT id FROM checkins WHERE evidence_id IS NULL OR evidence_id = ''").fetchall():
            conn.execute("UPDATE checkins SET evidence_id=? WHERE id=?", (str(uuid4()), row[0]))
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_checkins_evidence_id ON checkins(evidence_id)")

    def save(self, battery, note):
        if battery is None:
            raise ValueError("Battery telemetry is unavailable.")
        if len(note) > 500:
            raise ValueError("Note must be 500 characters or fewer.")
        identity = battery_identity(battery)
        charge = battery.remaining_percentage
        if charge is not None and not 0 <= charge <= 100:
            raise ValueError("Charge must be between 0 and 100 percent.")
        health = analyze_health(battery).capacity_health_pct
        if health is not None and not 0 <= health <= 100:
            health = None
        evidence = str(uuid4())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self._initialize(conn)
            conn.execute("""INSERT INTO checkins
                (recorded_at,battery_id,charge_percent,state,health_percent,cycle_count,note,evidence_id)
                VALUES (?,?,?,?,?,?,?,?)""",
                (datetime.now().astimezone().isoformat(), identity, charge, check_state(battery),
                 health, battery.cycle_count, note.strip(), evidence))
        return evidence

    def history(self, battery_id=None):
        if not self.path.exists():
            return []
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='checkins'").fetchone():
                return []
            query = "SELECT * FROM checkins"
            params = ()
            if battery_id:
                query += " WHERE battery_id=?"
                params = (battery_id,)
            return [dict(row) for row in conn.execute(query + " ORDER BY recorded_at DESC,id DESC", params)]
