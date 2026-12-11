"""Session settings and safe hand-offs to Windows-owned power controls."""

from __future__ import annotations

from psum.config import SETTINGS
from pathlib import Path
from psum.diagnostics import DiagnosticReportError, generate_report, is_running_as_admin


WINDOWS_POWER_SETTINGS = "ms-settings:powersleep"


def open_settings(parent, *, show_ids, on_apply) -> None:
    """Open PSUM preferences without modifying Windows power policy."""
    import os
    import queue
    import threading
    import time
    import webbrowser
    import tkinter as tk
    from tkinter import messagebox, ttk

    win = tk.Toplevel(parent)
    win.title("PSUM Settings")
    win.geometry("470x340")
    win.minsize(410, 300)
    win.transient(parent)

    tk.Label(win, text="Settings", font="PSUMDialogTitleFont").pack(
        anchor="w", padx=14, pady=(14, 4)
    )
    tk.Label(
        win,
        text="PSUM reads battery data only. Windows and Lenovo Vantage manage power policy.",
        wraplength=430,
    ).pack(anchor="w", padx=14, pady=(0, 10))

    privacy = tk.LabelFrame(win, text="Privacy", padx=10, pady=10)
    privacy.pack(fill="x", padx=14, pady=4)
    tk.Checkbutton(
        privacy,
        text="Show serial number and system ID in this session",
        variable=show_ids,
        command=on_apply,
    ).pack(anchor="w")
    tk.Label(
        privacy,
        text="Barcode and FRU remain visible; history never stores serial numbers.",
        wraplength=400,
    ).pack(anchor="w", pady=(4, 0))

    status = tk.LabelFrame(win, text="PSUM alerts", padx=10, pady=10)
    status.pack(fill="x", padx=14, pady=4)
    tk.Label(
        status,
        text=(
            f"Display-only: low {SETTINGS.alerts.low_battery_pct}% · "
            f"critical {SETTINGS.alerts.critical_battery_pct}% · "
            f"health warning {SETTINGS.alerts.health_warning_pct:.0f}%"
        ),
        wraplength=400,
    ).pack(anchor="w")

    links = tk.Frame(win)
    links.pack(fill="x", padx=14, pady=(8, 4))

    def open_windows_power() -> None:
        try:
            os.startfile(WINDOWS_POWER_SETTINGS)
        except OSError:
            webbrowser.open("https://support.microsoft.com/windows/power-battery")

    tk.Button(links, text="Windows Power & battery", command=open_windows_power).pack(
        side="left"
    )
    tk.Button(
        links,
        text="Lenovo battery help",
        command=lambda: webbrowser.open(SETTINGS.lenovo_battery_help_url),
    ).pack(side="left", padx=8)
    reports = tk.LabelFrame(win, text="Windows diagnostics", padx=10, pady=10)
    reports.pack(fill="x", padx=14, pady=4)
    elevated = is_running_as_admin()
    tk.Label(
        reports,
        text=(
            "Administrator mode active; all reports are available."
            if elevated
            else "Energy report and Sleep study are disabled. Run PSUM as administrator to enable them."
        ),
        wraplength=400,
    ).pack(anchor="w", pady=(0, 8))

    progress_status = tk.Label(reports, text="Ready")
    progress_status.pack(anchor="w", pady=(8, 2))
    progress = ttk.Progressbar(reports, maximum=60, mode="determinate")
    progress.pack(fill="x")
    report_buttons = []
    report_job = {"running": False, "started": 0.0, "kind": None}
    report_results = queue.SimpleQueue()

    def finish_report(kind: str, output: Path, error: Exception | None) -> None:
        if not win.winfo_exists():
            return
        report_job["running"] = False
        progress.stop()
        progress.configure(mode="determinate", value=0, maximum=60)
        for button, privileged in report_buttons:
            button.configure(state="normal" if elevated or not privileged else "disabled")
        if error is None:
            progress_status.configure(text=f"{kind.title()} report complete")
            try:
                os.startfile(output)
            except OSError as open_error:
                messagebox.showerror("Windows diagnostic report", str(open_error), parent=win)
            return
        progress_status.configure(text=f"{kind.title()} report failed")
        messagebox.showerror(
            "Windows diagnostic report",
            f"Could not generate the {kind} report.\n\n{error}\n\n"
            "If administrator privileges are required, close PSUM and run it "
            "from an elevated command prompt.",
            parent=win,
        )

    def update_progress() -> None:
        if not report_job["running"] or not win.winfo_exists():
            return
        try:
            finished_kind, output, error = report_results.get_nowait()
        except queue.Empty:
            pass
        else:
            finish_report(finished_kind, output, error)
            return
        elapsed = time.monotonic() - report_job["started"]
        kind = report_job["kind"]
        if kind == "energy" and elapsed < 60:
            progress.configure(mode="determinate", maximum=60, value=elapsed)
            progress_status.configure(text=f"Observing system… {int(elapsed)}/60 seconds")
        elif kind == "energy" and str(progress.cget("mode")) != "indeterminate":
            progress.configure(mode="indeterminate")
            progress.start(12)
            progress_status.configure(text="Finalizing Energy report…")
        win.after(250, update_progress)

    def make_report(kind: str) -> None:
        if report_job["running"]:
            return
        output = Path.cwd() / "reports" / f"psum-{kind}-report.html"
        report_job.update(running=True, started=time.monotonic(), kind=kind)
        for button, _privileged in report_buttons:
            button.configure(state="disabled")
        if kind != "energy":
            progress.configure(mode="indeterminate")
            progress.start(12)
            progress_status.configure(text=f"Generating {kind.title()} report…")
        update_progress()

        def worker() -> None:
            error = None
            try:
                generate_report(kind, output)
            except (DiagnosticReportError, OSError, ValueError) as caught:
                error = caught
            report_results.put((kind, output, error))

        threading.Thread(target=worker, daemon=True).start()

    for kind, label in (("battery", "Battery report"), ("energy", "Energy report"), ("sleep", "Sleep study")):
        privileged = kind in {"energy", "sleep"}
        button = tk.Button(
            reports,
            text=label,
            command=lambda k=kind: make_report(k),
            state="normal" if elevated or not privileged else "disabled",
        )
        button.pack(side="left", padx=3)
        report_buttons.append((button, privileged))
    tk.Button(win, text="Close", command=win.destroy).pack(
        anchor="e", padx=14, pady=(4, 12)
    )

    # Size from the completed layout so DPI and font scaling cannot clip the
    # diagnostics or Close buttons. Keep the window resizable for unusually
    # large accessibility text settings.
    win.update_idletasks()
    required_height = win.winfo_reqheight() + 8
    available_height = max(300, win.winfo_screenheight() - 80)
    win.geometry(f"470x{min(max(340, required_height), available_height)}")
    win.resizable(True, True)
