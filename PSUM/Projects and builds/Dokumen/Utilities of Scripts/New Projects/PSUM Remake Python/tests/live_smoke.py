"""Read-only live-provider + actual background-job + Tk page lifecycle check.

Run with python tests/live_smoke.py. No firmware/scheduler methods are called.
Only a temporary project-local diagnostic database is created and removed.
"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import main
import tempfile
from tkinter import messagebox
from gui.app import App, TITLES
from src.storage import Store


def run():
    with tempfile.TemporaryDirectory(dir=ROOT/'data') as directory:
        app = App(Store(directory),demo=True)
        app.demo = False
        failed = []
        def fail(title,text,**kwargs):
            failed.append(str(text))
            app.close()
        messagebox.showerror = fail
        def done(snapshot):
            app.receive_snapshot(snapshot)
            for page in TITLES:
                app.show_page(page)
                app.update_idletasks()
                assert app.table.get_children(),page
            available = sum(p['status'] == 'Available' for p in snapshot.providers.values())
            print(f'LIVE_GUI_OK pages={len(TITLES)} batteries={len(snapshot.batteries)} providers_available={available}/{len(snapshot.providers)} errors={len(snapshot.errors)}',flush=True)
            app.close()
        app.after(100,lambda:app.start_job('collect',(),done))
        app.mainloop()
        if failed:
            raise RuntimeError('; '.join(failed))
        print('CLEAN_TEARDOWN_OK',flush=True)


if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    run()
