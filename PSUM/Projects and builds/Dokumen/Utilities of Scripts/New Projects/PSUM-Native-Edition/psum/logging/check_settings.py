"""Small settings bridge to PSUM Check's Python/WinUI SQLite database."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from psum.analysis.thresholds import ChargeThresholds


def check_database_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "PSUM" / "psum.sqlite3"


class CheckSettings:
    def __init__(self, path: Path | None = None):
        self.path = path if path is not None else check_database_path()

    def load_thresholds(self) -> ChargeThresholds:
        # Opening the comparison must not create or migrate the shared database.
        if not self.path.exists():
            return ChargeThresholds()
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_settings'").fetchone() is None:
                return ChargeThresholds()
            values = dict(conn.execute(
                "SELECT key, value FROM app_settings WHERE key IN ('threshold_start', 'threshold_stop')"))
        try:
            return ChargeThresholds(int(values["threshold_start"]), int(values["threshold_stop"]))
        except (KeyError, ValueError, TypeError):
            return ChargeThresholds()

    def save_thresholds(self, values: ChargeThresholds) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as conn:
            with conn:
                conn.execute("CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                conn.executemany(
                    "INSERT INTO app_settings(key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (("threshold_start", str(values.start_percent)),
                     ("threshold_stop", str(values.stop_percent))),
                )
