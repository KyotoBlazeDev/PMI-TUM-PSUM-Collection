"""SQLite observation store. Survives restarts."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from psum.analysis.health import analyze_health
from psum.config import SETTINGS
from psum.models.battery import BatteryData


def default_db_path() -> Path:
    root = Path(__file__).resolve().parents[2]
    return root / SETTINGS.history_filename


class HistoryStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    source TEXT,
                    remaining_pct INTEGER,
                    remaining_wh REAL,
                    fcc_wh REAL,
                    design_wh REAL,
                    health_pct REAL,
                    cycle_count INTEGER,
                    voltage REAL,
                    temperature_c REAL,
                    power_w REAL,
                    lenovo_health TEXT,
                    raw_json TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS calibration_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    state TEXT NOT NULL,
                    reason TEXT,
                    details TEXT
                )
                """
            )

    def add_observation(self, battery: BatteryData) -> None:
        ts = (battery.collected_at or datetime.now(timezone.utc)).isoformat()
        health = analyze_health(battery).capacity_health_pct
        payload = {
            "provenance": battery.provenance,
            "lenovo_health": battery.lenovo_health,
            "status": battery.status,
        }
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO observations (
                    timestamp, source, remaining_pct, remaining_wh, fcc_wh,
                    design_wh, health_pct, cycle_count, voltage, temperature_c,
                    power_w, lenovo_health, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    battery.source,
                    battery.remaining_percentage,
                    battery.remaining_capacity_wh,
                    battery.full_charge_capacity_wh,
                    battery.design_capacity_wh,
                    health,
                    battery.cycle_count,
                    battery.voltage,
                    battery.temperature_c,
                    battery.wattage,
                    battery.lenovo_health,
                    json.dumps(payload),
                ),
            )

    def observations(self, live_only: bool = True) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM observations ORDER BY timestamp ASC"
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            source = (item.get("source") or "").lower()
            if live_only and ("example" in source or source == ""):
                continue
            item["timestamp"] = datetime.fromisoformat(item["timestamp"])
            result.append(item)
        return result

    def purge_example_rows(self) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM observations WHERE source LIKE '%Example%' OR source IS NULL"
            )
            return cur.rowcount

    def add_calibration_event(self, state: str, reason: str, details: dict | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO calibration_events (timestamp, state, reason, details)
                VALUES (?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    state,
                    reason,
                    json.dumps(details or {}),
                ),
            )

    def last_calibration(self) -> datetime | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT timestamp FROM calibration_events
                WHERE state = 'completed'
                ORDER BY timestamp DESC LIMIT 1
                """
            ).fetchone()
        if not row:
            return None
        return datetime.fromisoformat(row["timestamp"])
