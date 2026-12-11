"""Shared local check-in form and history viewer."""

from psum.logging.checkins import CheckInStore, battery_identity, identity_description


def open_checkins(parent, get_battery, *, store=None):
    import sqlite3
    import tkinter as tk
    from tkinter import ttk, messagebox

    store = store if store is not None else CheckInStore()
    # Freeze the selected pack so notes cannot silently move to another pack.
    from copy import deepcopy
    battery = deepcopy(get_battery())
    try:
        identity = battery_identity(battery) if battery is not None else None
    except ValueError:
        identity = None
    win = tk.Toplevel(parent)
    win.title("PSUM Check-compatible check-ins")
    win.geometry("850x520")
    win.minsize(680, 460)
    win.transient(parent)
    frame = tk.Frame(win, padx=12, pady=12)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text=f"Selected Windows identity hash: {identity or 'unavailable — saving disabled'}\n"
              f"{identity_description(battery)}\n"
              "Manual snapshot at window opening; reopen after refreshing to capture newer telemetry.",
              wraplength=800).pack(anchor="w")
    tk.Label(frame, text="Hashes use Windows manufacturer, name, and DeviceID. Changed or missing fields can split one physical battery's history.\n"
              "Older check-ins do not store manufacturer names; different hashes do not prove different physical batteries.",
              wraplength=800).pack(anchor="w", pady=4)
    tk.Label(frame, text="Note (up to 500 characters)").pack(anchor="w", pady=(8, 0))
    note = tk.Text(frame, height=3, wrap="word")
    note.pack(fill="x")
    controls = tk.Frame(frame)
    controls.pack(fill="x", pady=8)
    only_selected = tk.BooleanVar(value=False)
    table = tk.Frame(frame)
    table.pack(fill="both", expand=True)
    table.rowconfigure(0, weight=1)
    table.columnconfigure(0, weight=1)
    tree = ttk.Treeview(table, columns=("time", "battery", "charge", "state", "health", "cycles"), show="headings", height=10)
    for key, title in zip(tree['columns'], ("Recorded", "Windows identity hash", "Charge %", "State", "Health %", "Cycles")):
        tree.heading(key, text=title)
        tree.column(key, width=120)
    tree.column("time", width=190, minwidth=170)
    tree.column("battery", width=160, minwidth=150)
    tree.grid(row=0, column=0, sticky="nsew")
    scrollbar = tk.Scrollbar(table, orient="vertical", command=tree.yview)
    scrollbar.grid(row=0, column=1, sticky="ns")
    horizontal = tk.Scrollbar(table, orient="horizontal", command=tree.xview)
    horizontal.grid(row=1, column=0, sticky="ew")
    tree.configure(yscrollcommand=scrollbar.set, xscrollcommand=horizontal.set)
    details = tk.Label(frame, wraplength=800)
    details.pack(fill="x", pady=8)
    rows = {}

    def reload():
        try:
            records = store.history(identity if only_selected.get() else None)
        except (OSError, sqlite3.Error) as error:
            messagebox.showerror("Cannot read check-ins", str(error), parent=win)
            return
        tree.delete(*tree.get_children())
        rows.clear()
        details.configure(text="Shared with PSUM Check Python/WinUI. No physical inspection is recorded here.")
        for row in records:
            key = str(row['id'])
            rows[key] = row
            tree.insert('', 'end', iid=key, values=tuple(row.get(field) if row.get(field) is not None else 'Unknown'
                        for field in ('recorded_at', 'battery_id', 'charge_percent', 'state', 'health_percent', 'cycle_count')))

    def save():
        try:
            evidence = store.save(battery, note.get('1.0', 'end-1c'))
        except (ValueError, OSError, sqlite3.Error) as error:
            messagebox.showerror("Cannot save check-in", str(error), parent=win)
            return
        reload()
        details.configure(text=f"Saved locally. Evidence ID: {evidence}")

    def selected(_):
        keys = tree.selection()
        if keys:
            row = rows[keys[0]]
            details.configure(text=f"Windows identity hash: {row['battery_id']} — historical manufacturer not stored\n"
                              f"Evidence ID: {row.get('evidence_id') or 'Not assigned in this legacy record'}\nNote: {row.get('note', '')}")

    tk.Button(controls, text="Save check-in", command=save, state='normal' if identity else 'disabled').pack(side="left")
    tk.Button(controls, text="Reload history", command=reload).pack(side="left", padx=8)
    tk.Checkbutton(controls, text="Matching identity hash only", variable=only_selected, command=reload,
                    state='normal' if identity else 'disabled').pack(side="left")
    tree.bind('<<TreeviewSelect>>', selected)
    reload()
