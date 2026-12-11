"""PSUM native Python/Tkinter entry point."""
import argparse
import json
import multiprocessing
import os
from pathlib import Path
import site
import sys


def bootstrap():
    deps = Path(__file__).resolve().parent/'.deps'
    # Project-local binary wheels must match the running Python ABI.
    if os.name == 'nt' and not (deps/'pywin32_system32'/f'pythoncom{sys.version_info.major}{sys.version_info.minor}.dll').is_file():
        return
    if deps.is_dir():
        site.addsitedir(str(deps))
        for folder in (deps/'win32',deps/'win32/lib',deps/'pywin32_system32'):
            if folder.is_dir():
                sys.path.insert(0,str(folder))
        if os.name == 'nt' and (deps/'pywin32_system32').is_dir():
            global _dll_directory
            _dll_directory = os.add_dll_directory(str(deps/'pywin32_system32'))


bootstrap()


def main():
    parser = argparse.ArgumentParser(description='PowerSimple Utility Management — Python Tkinter')
    parser.add_argument('--demo',action='store_true',help='Use clearly labeled simulated telemetry; do not write history or firmware')
    parser.add_argument('--smoke-test',action='store_true',help='Render every page using simulated data and close')
    parser.add_argument('--calibration-monitor',action='store_true',help='Collect and record FCC observations without opening a GUI')
    parser.add_argument('--data-dir',type=Path,help='Override the project-local data directory')
    args = parser.parse_args()
    from src.storage import Store, update_calibration
    store = Store(args.data_dir)
    if args.calibration_monitor:
        from src.providers import collect
        snap = collect()
        store.record(snap)
        states = {}
        for b in snap.batteries:
            states[b.key] = update_calibration(b,store.calibration(b.key))
            store.save_calibration(b.key,states[b.key])
        print(json.dumps({'batteries':len(snap.batteries),'states':states,'errors':snap.errors}))
        return 0 if snap.batteries else 1
    from gui.app import App
    app = App(store,demo=args.demo or args.smoke_test,smoke=args.smoke_test)
    app.mainloop()
    return 0


if __name__ == '__main__':
    multiprocessing.freeze_support()
    raise SystemExit(main())
