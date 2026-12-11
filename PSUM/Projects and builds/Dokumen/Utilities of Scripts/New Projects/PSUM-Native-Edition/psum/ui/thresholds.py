"""Read-only threshold comparison using the dashboard's current selected pack."""

from psum.analysis.thresholds import ChargeThresholds, diagnose_thresholds
from psum.logging.check_settings import CheckSettings


def open_threshold_comparison(parent, get_battery, *, settings=None):
    import sqlite3
    import tkinter as tk
    from tkinter import ttk, messagebox

    settings = settings if settings is not None else CheckSettings()
    load_error = None
    try:
        saved = settings.load_thresholds()
    except (OSError, sqlite3.Error) as error:
        saved = ChargeThresholds()
        load_error = str(error)

    win = tk.Toplevel(parent)
    win.title("Charge threshold comparison")
    win.transient(parent)
    frame = tk.Frame(win, padx=14, pady=14)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text="Compare entered values — actual settings unverified").grid(
        row=0, column=0, columnspan=4, sticky="w")
    start = tk.StringVar(value=str(saved.start_percent))
    stop = tk.StringVar(value=str(saved.stop_percent))
    for column, label, variable in ((0, "Start %", start), (2, "Stop %", stop)):
        tk.Label(frame, text=label).grid(row=1, column=column, pady=10)
        tk.Spinbox(frame, from_=0, to=100, textvariable=variable, width=7).grid(
            row=1, column=column + 1, padx=8)
    observed = tk.Label(frame, wraplength=480)
    observed.grid(row=2, column=0, columnspan=4, sticky="w")
    result = tk.Label(frame, wraplength=480)
    result.grid(row=3, column=0, columnspan=4, sticky="w", pady=10)
    tk.Label(frame, text="Uses the selected dashboard battery. Updates follow dashboard polling.\n"
              "Save comparison shares these inputs with PSUM Check Python/WinUI.\n"
              "Change actual charging settings in Lenovo Vantage.",
              wraplength=480).grid(row=4, column=0, columnspan=4, sticky="w")
    save_status = tk.Label(frame, text=("Could not load saved values: " + load_error if load_error else
                                       "Loaded saved comparison, or defaults if none are valid."), wraplength=480)
    save_status.grid(row=6, column=0, columnspan=4, sticky="w", pady=8)

    def save():
        try:
            values = ChargeThresholds(int(start.get()), int(stop.get()))
            settings.save_thresholds(values)
        except (ValueError, OSError, sqlite3.Error) as error:
            messagebox.showerror("Cannot save comparison", str(error), parent=win)
            return
        save_status.configure(text=f"Saved comparison locally to {settings.path}")

    tk.Button(frame, text="Save comparison", command=save).grid(row=5, column=0, columnspan=4, sticky="w", pady=8)

    def render(*_):
        battery = get_battery()
        if battery is None:
            observed.configure(text="No battery telemetry available")
        else:
            charge = battery.remaining_percentage
            ac = {True: "connected", False: "disconnected", None: "unknown"}.get(battery.power_online)
            charging = {True: "yes", False: "no", None: "unknown"}.get(battery.charging)
            observed.configure(text=f"Battery #{battery.battery_id if battery.battery_id is not None else '?'}: "
                               f"{str(charge) + '%' if charge is not None else 'unknown charge'}; "
                               f"AC {ac}; charging {charging}")
        try:
            values = ChargeThresholds(int(start.get()), int(stop.get()))
            result.configure(text=diagnose_thresholds(battery, values))
        except ValueError:
            result.configure(text="Enter whole percentages with 0 <= start < stop <= 100.")

    timer = None

    def tick():
        nonlocal timer
        render()
        timer = win.after(1000, tick)

    def destroyed(event):
        if event.widget is win and timer is not None:
            win.after_cancel(timer)

    start.trace_add("write", render)
    stop.trace_add("write", render)
    win.bind("<Destroy>", destroyed)
    tick()
