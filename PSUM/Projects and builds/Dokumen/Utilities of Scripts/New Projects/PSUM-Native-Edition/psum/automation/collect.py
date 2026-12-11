"""One observation pass: collect → persist → evaluate calibration."""

from __future__ import annotations

from psum.analysis.calibration import evaluate_calibration
from psum.collector import CollectionResult, collect_all
from psum.logging.history import HistoryStore
from psum.models.battery import example_battery


def run_observation(store: HistoryStore | None = None) -> CollectionResult:
    store = store or HistoryStore()
    try:
        result = collect_all()
    except Exception:
        battery = example_battery()
        return CollectionResult(
            battery=battery,
            odometer=None,
            system=None,
            errors=["live collect failed"],
        )

    for pack in result.batteries or [result.battery]:
        store.add_observation(pack)
    status = evaluate_calibration(
        result.battery,
        store.observations(),
        store.last_calibration(),
    )
    store.add_calibration_event(status.state, status.reason)
    return result
