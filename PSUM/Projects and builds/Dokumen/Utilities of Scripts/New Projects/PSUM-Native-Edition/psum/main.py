from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# OpenCV reads this only during its first import. Configure it at the process
# entry point, before any application module can import cv2.
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "40000000")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from psum.analysis.calibration import evaluate_calibration
from psum.analysis.health import analyze_health
from psum.analysis.reliability import score_reliability
from psum.analysis.resistance import calculate_load_resistance, estimate_resistance_mohm
from psum.analysis.trends import Observation, analyze_trends
from psum.collector import collect_all
from psum.logging.history import HistoryStore
from psum.models.battery import unavailable_battery
from psum.ui.dialog import format_dialog_text, show_message_box
from psum.ui.report import print_report


def _looks_like_example(battery) -> bool:
    source = f"{battery.source} {battery.primary_source}"
    return "example" in source.lower()


def load() -> tuple:
    try:
        result = collect_all()
        packs = result.batteries or [result.battery]
        return (
            result.battery,
            result.odometer,
            result.system,
            result.errors,
            True,
            result.warnings or [],
            result.policy,
            packs,
            result.warranty or [],
        )
    except Exception as error:
        message = str(error)
        print(f" Live WMI unavailable ({message})")
        if "win32com" in message:
            print(" pywin32 is not installed in this Python interpreter.")
            print(" Activate the project venv, then run:")
            print("   python -m pip install pywin32")
            print("   python -c \"import win32com.client; print('ok')\"")
            print("   python -m psum.main --raw")
        print(" No live battery data is available. Showing unavailable fields only.\n")
        extra = []
        if "win32com" in message:
            extra.append("Lenovo SIF/Vantage cannot be probed until pywin32 is installed.")
        unavailable = unavailable_battery()
        return unavailable, None, None, [message], False, extra, None, [unavailable], []


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="PSUM Native Edition")
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Print raw Lenovo and Windows WMI before the normalized report",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not write this observation to the local history database",
    )
    parser.add_argument(
        "--dialog",
        action="store_true",
        help="Also show the summary in a Windows message box",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Open a Tkinter dashboard window",
    )
    parser.add_argument(
        "--show-ids",
        action="store_true",
        help="Show serial, barcode, and system ID (hidden by default)",
    )
    args = parser.parse_args(argv)

    if args.gui:
        from psum.ui.app import launch_gui

        launch_gui(load, show_ids=args.show_ids)
        return

    (
        battery,
        odometer,
        system,
        _errors,
        live,
        warnings,
        policy,
        packs,
        _warranty,
    ) = load()
    if not packs:
        packs = [battery]
    health = analyze_health(battery)
    from psum.analysis.quality import catalog_fields

    battery.quality = catalog_fields(battery, health)
    reliability = score_reliability(battery, health)
    resistance = estimate_resistance_mohm(battery.voltage, battery.wattage)
    load_res = calculate_load_resistance(battery.voltage, battery.wattage)

    store = HistoryStore()
    store.purge_example_rows()
    if live and not args.no_save and not _looks_like_example(battery):
        for pack in packs or [battery]:
            if not _looks_like_example(pack):
                store.add_observation(pack)

    calibration = None
    trend = None
    if live:
        history = store.observations(live_only=True)
        calibration = evaluate_calibration(battery, history, store.last_calibration())
        trend = analyze_trends([
            Observation(timestamp=row["timestamp"], fcc_wh=row["fcc_wh"],
                        design_wh=row["design_wh"], health_pct=row["health_pct"],
                        cycle_count=row["cycle_count"], voltage=row["voltage"],
                        temperature_c=row["temperature_c"], power_w=row["power_w"],
                        remaining_wh=row["remaining_wh"])
            for row in history
        ])

    print_report(
        battery=battery,
        health=health,
        reliability=reliability,
        odometer=odometer,
        system=system,
        calibration=calibration,
        trend=trend,
        resistance=resistance,
        load=load_res,
        show_raw=args.raw,
        warnings=warnings,
        policy=policy,
        show_ids=args.show_ids,
    )
    if args.dialog:
        show_message_box(
            "PSUM Battery",
            format_dialog_text(battery, health, warnings, show_ids=args.show_ids),
        )


if __name__ == "__main__":
    main()
