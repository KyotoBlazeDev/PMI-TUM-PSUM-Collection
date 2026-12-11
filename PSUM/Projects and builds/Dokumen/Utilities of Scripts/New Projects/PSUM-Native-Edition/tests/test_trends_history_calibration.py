from datetime import datetime, timedelta, timezone
from pathlib import Path

from psum.analysis.calibration import evaluate_calibration
from psum.analysis.resistance import estimate_resistance_mohm
from psum.analysis.trends import Observation, analyze_trends
from psum.logging.history import HistoryStore
from psum.models.battery import example_battery


def test_trend_requires_two_points():
    now = datetime.now(timezone.utc)
    report = analyze_trends(
        [Observation(now, 22.94, 39.96, 57.41, 331, 11.2, None, 0, 11.26)]
    )
    assert report.samples == 1
    assert report.fcc_change_wh is None
    assert "two observations" in report.note


def test_trend_delta():
    now = datetime.now(timezone.utc)
    rows = [
        Observation(now - timedelta(days=30), 24.00, 39.96, 60.0, 300, 11.2, 27.0, 0, 12.0),
        Observation(now, 22.94, 39.96, 57.41, 331, 11.2, 27.0, 0, 11.26),
    ]
    report = analyze_trends(rows)
    assert report.samples == 2
    assert report.fcc_change_wh is not None
    assert round(report.fcc_change_wh, 2) == -1.06
    assert report.cycle_change == 31


def test_history_persists(tmp_path: Path):
    store = HistoryStore(tmp_path / "hist.sqlite3")
    store.add_observation(example_battery())
    store.add_observation(example_battery())
    rows = store.observations(live_only=False)
    assert len(rows) == 2
    assert rows[0]["fcc_wh"] == 51.0


def test_history_connections_close_after_transaction(tmp_path: Path):
    import sqlite3
    import pytest

    store = HistoryStore(tmp_path / "closed.sqlite3")
    with store._connect() as connection:
        connection.execute("SELECT 1")
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")


def test_history_hides_example_from_trends(tmp_path: Path):
    store = HistoryStore(tmp_path / "hist.sqlite3")
    store.add_observation(example_battery())
    assert store.observations(live_only=True) == []
    assert store.purge_example_rows() == 1
    assert store.observations(live_only=False) == []


def test_calibration_collecting_state():
    battery = example_battery()
    status = evaluate_calibration(battery, history=[])
    assert status.state == "collecting"
    assert status.eligible is False


def test_calibration_cooldown():
    battery = example_battery()
    now = datetime.now(timezone.utc)
    status = evaluate_calibration(
        battery,
        history=[],
        last_calibration=now - timedelta(days=10),
        now=now,
    )
    assert status.state == "cooldown"
    assert status.eligible is False


def test_resistance_withheld_without_rest_voltage():
    result = estimate_resistance_mohm(11.21, 15.0)
    assert result.milliohms is None
    assert result.estimated is False


def test_resistance_estimated_when_drop_known():
    result = estimate_resistance_mohm(11.00, 22.0, rest_voltage_v=11.21)
    assert result.estimated is True
    assert result.milliohms is not None
    assert result.milliohms > 0


def test_calibration_zero_energy_still_detects_gauge_disagreement():
    now = datetime.now(timezone.utc)
    battery = example_battery()
    battery.full_charge_capacity_wh = 50.0
    battery.remaining_capacity_wh = 0.0
    battery.remaining_percentage = 100
    history = [
        {"timestamp": now - timedelta(hours=6 * i), "fcc_wh": 50.0}
        for i in range(4, -1, -1)
    ]
    status = evaluate_calibration(battery, history, now=now)
    assert status.state == "recommended"
    assert status.eligible is True


def test_history_withholds_uncertain_health_and_preserves_raw_capacity(tmp_path):
    battery = example_battery()
    battery.source = "Windows WMI"
    battery.full_charge_capacity_wh = 50.0
    battery.remaining_capacity_wh = 0.0
    battery.remaining_percentage = 100
    store = HistoryStore(tmp_path / "uncertain.sqlite3")
    store.add_observation(battery)
    row = store.observations()[0]
    assert row["health_pct"] is None
    assert row["fcc_wh"] == 50.0
    assert row["remaining_wh"] == 0.0
    assert row["remaining_pct"] == 100
