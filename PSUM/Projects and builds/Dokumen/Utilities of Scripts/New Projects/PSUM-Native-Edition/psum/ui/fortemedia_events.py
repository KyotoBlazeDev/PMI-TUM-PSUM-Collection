"""Read-only Fortemedia Guard event viewer."""

from __future__ import annotations

from psum.collector.fortemedia_events import SOURCE_NAME, read_fortemedia_guard_events
from psum.fortemedia_guard import guard_installed, guard_status, run_guard_elevated
from psum.i18n import format_datetime
from psum.ui.widgets import copy_to_clipboard


def open_fortemedia_events(parent) -> None:
    import queue
    import threading
    import tkinter as tk
    from tkinter import messagebox, ttk

    win = tk.Toplevel(parent)
    win.title("Fortemedia Guard Events")
    win.geometry("840x530")
    win.minsize(620, 410)
    win.transient(parent)

    tk.Label(win, text="Fortemedia Guard events", font="PSUMDialogTitleFont").pack(
        anchor="w", padx=12, pady=(12, 2)
    )
    tk.Label(
        win,
        text=f"Read-only view of Application log source: {SOURCE_NAME}",
    ).pack(anchor="w", padx=12, pady=(0, 8))

    # Reserve the footer before expandable content. At high display scaling,
    # the event table yields height instead of pushing Close off-screen.
    buttons = tk.Frame(win)
    buttons.pack(fill="x", padx=12, pady=10, side="bottom")

    table_frame = tk.Frame(win)
    table_frame.pack(fill="both", expand=True, padx=12)
    columns = ("time", "id", "level", "event")
    table = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="browse")
    for key, title, width in (
        ("time", "Time", 155), ("id", "ID", 60),
        ("level", "Level", 90), ("event", "Event", 450),
    ):
        table.heading(key, text=title)
        table.column(key, width=width, stretch=key == "event")
    scroll = tk.Scrollbar(table_frame, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    table.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    detail = tk.Text(win, height=4, wrap="word", state="disabled")
    detail.pack(fill="x", padx=12, pady=(8, 0))
    events = []

    guard_controls = tk.LabelFrame(win, text="Fortemedia Guard", padx=8, pady=8)
    guard_controls.pack(fill="x", padx=12, pady=(8, 0))
    guard_header = tk.Frame(guard_controls)
    guard_header.pack(fill="x")
    guard_message = tk.Label(
        guard_header,
        text=(
            "Status is read-only and may take several seconds while Windows checks "
            "services, tasks, and drivers."
        ),
        wraplength=500,
    )
    guard_message.pack(side="left", fill="x", expand=True)
    guard_output = tk.Text(
        guard_controls,
        height=6,
        wrap="none",
        state="disabled",
        font=("Consolas", 9),
    )
    guard_output.pack(fill="x", pady=(8, 0))
    guard_buttons = {}
    results = queue.SimpleQueue()

    def show_selected(_event=None) -> None:
        selected = table.selection()
        text = ""
        if selected:
            index = int(selected[0])
            item = events[index]
            text = item.details or item.description
        detail.configure(state="normal")
        detail.delete("1.0", "end")
        detail.insert("1.0", text)
        detail.configure(state="disabled")

    def refresh() -> None:
        nonlocal events
        try:
            events = read_fortemedia_guard_events()
        except Exception as error:
            messagebox.showerror("Fortemedia Guard Events", str(error), parent=win)
            return
        table.delete(*table.get_children())
        for index, item in enumerate(events):
            table.insert("", "end", iid=str(index), values=(
                format_datetime(item.timestamp), item.event_id, item.level, item.description
            ))
        if events:
            table.selection_set("0")
            table.focus("0")
        show_selected()

    def copy_events() -> None:
        lines = [f"{format_datetime(e.timestamp)}\t{e.event_id}\t{e.level}\t{e.description}"
                 for e in events]
        copy_to_clipboard(win, "\n".join(lines))

    def finish_guard_action() -> None:
        try:
            mode, output, error = results.get_nowait()
        except queue.Empty:
            if win.winfo_exists():
                win.after(150, finish_guard_action)
            return
        if not win.winfo_exists():
            return
        for button in guard_buttons.values():
            button.configure(state="normal")
        if error is not None:
            guard_message.configure(text=f"{mode} failed")
            guard_output.configure(state="normal")
            guard_output.delete("1.0", "end")
            guard_output.insert("1.0", str(error))
            guard_output.configure(state="disabled")
            messagebox.showerror(
                "Fortemedia Guard",
                f"{mode} failed. Full PowerShell details are shown in the "
                "Fortemedia Guard results panel.",
                parent=win,
            )
            return
        guard_message.configure(text=f"{mode} complete")
        if output:
            guard_output.configure(state="normal")
            guard_output.delete("1.0", "end")
            guard_output.insert("1.0", output)
            guard_output.configure(state="disabled")
        installed = guard_installed(output) if mode == "Status" else mode == "Install"
        guard_buttons["Install"].configure(state="disabled" if installed else "normal")
        guard_buttons["Uninstall"].configure(state="normal" if installed else "disabled")
        guard_buttons["Status"].configure(state="normal")
        refresh()

    def start_guard_action(mode: str) -> None:
        if mode == "Install" and not messagebox.askyesno(
            "Install Fortemedia Guard",
            "Install the guard, create two scheduled tasks, and disable/stop "
            "FMAPOService? Windows will request administrator approval.",
            parent=win,
        ):
            return
        if mode == "Uninstall" and not messagebox.askyesno(
            "Uninstall Fortemedia Guard",
            "Remove the guard's scheduled tasks? The disabled service setting, "
            "event source, installed script, and audit logs will be retained.",
            parent=win,
        ):
            return
        for button in guard_buttons.values():
            button.configure(state="disabled")
        guard_message.configure(
            text=(
                "Loading Status… This may take several seconds while Windows checks "
                "services, scheduled tasks, and the driver inventory."
                if mode == "Status"
                else f"Running {mode}… Please wait for PowerShell to finish."
            )
        )
        guard_output.configure(state="normal")
        guard_output.delete("1.0", "end")
        guard_output.insert("1.0", f"Running {mode}…")
        guard_output.configure(state="disabled")

        def worker() -> None:
            output = ""
            error = None
            try:
                if mode == "Status":
                    output = guard_status()
                else:
                    output = run_guard_elevated(mode)
            except Exception as caught:
                error = caught
            results.put((mode, output, error))

        threading.Thread(target=worker, daemon=True).start()
        win.after(150, finish_guard_action)

    for mode in ("Status", "Install", "Uninstall"):
        button = tk.Button(
            guard_header,
            text=mode,
            command=lambda selected=mode: start_guard_action(selected),
        )
        button.pack(side="left", padx=(6, 0))
        guard_buttons[mode] = button

    table.bind("<<TreeviewSelect>>", show_selected)
    tk.Button(buttons, text="Refresh", command=refresh).pack(side="left")
    tk.Button(buttons, text="Copy", command=copy_events).pack(side="left", padx=8)
    tk.Button(buttons, text="Close", command=win.destroy).pack(side="right")
    win.bind("<F5>", lambda _event: refresh())
    win.bind("<Escape>", lambda _event: win.destroy())
    refresh()
    start_guard_action("Status")
