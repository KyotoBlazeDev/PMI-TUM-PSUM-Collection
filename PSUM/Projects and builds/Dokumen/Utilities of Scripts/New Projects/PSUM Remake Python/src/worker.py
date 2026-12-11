"""Isolated jobs keep COM/provider hangs away from the Tk event loop."""
import traceback
from .providers import collect
from .storage import Store, update_calibration
from . import actions


def run_job(events, kind, args, directory):
    try:
        store = Store(directory)
        if kind == 'collect':
            value = collect(lambda text: events.put(('progress',text)))
            store.record(value)
            for battery in value.batteries:
                state = update_calibration(battery,store.calibration(battery.key))
                store.save_calibration(battery.key,state)
        elif kind == 'bios':
            value = actions.bios_catalog(*args)
        elif kind == 'history':
            value = actions.capacity_history()
        elif kind == 'threshold':
            value = actions.set_thresholds(*args)
        elif kind == 'schedule':
            value = actions.schedule(*args)
        elif kind == 'export':
            value = actions.export_report(*args,store)
        else:
            raise ValueError('Unknown job: '+kind)
        events.put(('done',value))
    except Exception as exc:
        events.put(('error',f'{type(exc).__name__}: {exc}'))
