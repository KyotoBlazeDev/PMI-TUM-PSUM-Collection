"""Optional Teletext presentation of the existing PSUM battery snapshot."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys
from textwrap import wrap

from psum.analysis.health import analyze_health
from psum.analysis.power_status import summarize_power


PAGES = ("P100 Status", "P101 Pack", "P102 Health", "P103 Messages")


def footer_page(x: float, width: float) -> int:
    """Map a footer click to P100-P103, including clicks at the edges."""
    section_width = max(width / len(PAGES), 1)
    section = min(len(PAGES) - 1, max(0, int(x / section_width)))
    return 100 + section


def _font_family(window):
    """Use LtATC's bundled Bedstead font when Tk can see it."""
    import tkinter as tk
    import tkinter.font as tkfont

    font_path = Path(__file__).resolve().parent.parent / "assets" / "bedstead.otf"
    if sys.platform == "win32" and font_path.exists():
        try:
            import ctypes

            ctypes.windll.gdi32.AddFontResourceExW(str(font_path), 0x10, 0)
            window.tk.call("font", "families")
        except (OSError, AttributeError, tk.TclError):
            pass
    return "Bedstead" if "Bedstead" in tkfont.families(window) else "Consolas"


def page_lines(page: int, snapshot: dict) -> list[str]:
    """Build display-only pages; unavailable readings stay unavailable."""
    packs = snapshot.get("batteries") or []
    battery = snapshot.get("battery")
    if battery is None:
        return ["NO BATTERY DATA", "Press F5 to refresh PSUM."]

    def value(item, suffix=""):
        return "--" if item is None else f"{item}{suffix}"

    if page == 100:
        return [
            "BATTERY STATUS",
            "",
            f"Packs detected       {len(packs) or 1}",
            f"Charge               {value(battery.remaining_percentage, '%')}",
            f"State                {value(battery.status)}",
            f"Remaining            {value(battery.remaining_capacity_wh, ' Wh')}",
            f"Source               {value(battery.source)}",
        ]
    if page == 101:
        return [
            "BATTERY PACK",
            "",
            f"Manufacturer         {value(battery.manufacturer)}",
            f"FRU                  {value(battery.fru_part_number)}",
            f"Design capacity      {value(battery.design_capacity_wh, ' Wh')}",
            f"Full charge          {value(battery.full_charge_capacity_wh, ' Wh')}",
            f"Cycles               {value(battery.cycle_count)}",
        ]
    if page == 102:
        report = snapshot.get("health") or analyze_health(battery)
        health = (
            round(report.capacity_health_pct)
            if report.capacity_health_pct is not None
            else None
        )
        return [
            "BATTERY HEALTH",
            "",
            f"Capacity health      {value(health, '%')}",
            f"Assessment           {value(report.capacity_class)}",
            f"Lenovo health        {value(battery.lenovo_health)}",
            f"Temperature          {value(battery.temperature_c, ' C')}",
            f"Voltage              {value(battery.voltage, ' V')}",
        ]
    meter = summarize_power(battery)
    messages = [
        "SYSTEM MESSAGES",
        "",
    ]
    for warning in meter.warnings:
        messages.extend(wrap(warning, width=38))
    messages.extend([
        "Teletext is a read-only PSUM view.",
        "Readings come from the classic dashboard.",
        "-- means the value is unavailable.",
    ])
    return messages


def open_teletext(parent, snapshot: dict, on_refresh):
    """Open a LtATC-inspired 40 by 25 Tk Teletext canvas."""
    import tkinter as tk
    from tkinter import ttk

    window = tk.Toplevel(parent)
    window.title("PSUM Teletext")
    window.geometry("800x560")
    window.minsize(600, 430)
    window.configure(bg="black")
    page = {"number": 100}
    family = _font_family(window)
    controls = tk.Frame(window)
    controls.pack(fill="x")
    ttk.Button(controls, text="◀", width=3, command=lambda: step(-1)).pack(side="left")
    selected = tk.StringVar(value=PAGES[0])
    chooser = ttk.Combobox(controls, values=PAGES, textvariable=selected, state="readonly", width=16)
    chooser.pack(side="left", padx=4)
    ttk.Button(controls, text="▶", width=3, command=lambda: step(1)).pack(side="left")
    ttk.Button(controls, text="Refresh", command=on_refresh).pack(side="right")
    canvas = tk.Canvas(window, bg="black", highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    def step(direction):
        choose(100 + (page["number"] - 100 + direction) % len(PAGES))

    def show(number=None):
        if number is not None:
            page["number"] = number
        try:
            exists = window.winfo_exists()
        except tk.TclError:
            return
        if not exists:
            return
        selected.set(PAGES[page["number"] - 100])
        canvas.delete("all")
        width, height = max(canvas.winfo_width(), 1), max(canvas.winfo_height(), 1)
        cell_w, cell_h = width / 40, height / 25
        face = (family, max(8, min(int(cell_h * .75), int(cell_w * 1.35))))

        def put(col, row, value, color="#ffffff"):
            canvas.create_text((col + .5) * cell_w, (row + .5) * cell_h,
                               text=str(value)[:40 - col], anchor="w", fill=color, font=face)

        canvas.create_rectangle(0, 0, width, cell_h, fill="#0000ff", outline="")
        canvas.create_rectangle(0, cell_h, width, cell_h * 2, fill="#001060", outline="")
        put(0, 0, f"P{page['number']} PSUM {PAGES[page['number'] - 100][5:].upper():<17} {datetime.now():%H:%M}")
        put(0, 1, "BATTERY MONITOR  /  LIVE READINGS", "#00ffff")
        put(0, 2, "=" * 40, "#ffff00")
        for row, line in enumerate(page_lines(page["number"], snapshot), 4):
            put(1, row, line, "#ffff00" if row == 4 else "#ffffff")
        put(0, 23, "=" * 40, "#ffff00")
        footer = ((100, 0, "#ff0000"), (101, 10, "#00ff00"),
                  (102, 20, "#ffff00"), (103, 30, "#0000ff"))
        for number, col, color in footer:
            canvas.create_rectangle(
                col * cell_w, 24 * cell_h, (col + 10) * cell_w, height,
                fill=color, outline="white" if number == page["number"] else "", width=2,
            )
        for col, label, color in ((1, "100 STATUS", "white"), (11, "101 PACK", "black"),
                                  (21, "102 HEALTH", "black"), (31, "103 MSGS", "white")):
            put(col, 24, label, color)

    def choose(number):
        show(number)

    chooser.bind("<<ComboboxSelected>>", lambda _event: choose(100 + PAGES.index(selected.get())))
    canvas.bind("<Configure>", lambda _event: show())
    def click(event):
        canvas.focus_force()
        if event.y >= canvas.winfo_height() * 24 / 25:
            choose(footer_page(event.x, canvas.winfo_width()))

    canvas.bind("<Button-1>", click)

    for key, number in (("r", 100), ("g", 101), ("y", 102), ("b", 103)):
        window.bind(key, lambda _event, n=number: choose(n))
    window.bind("<Left>", lambda _event: step(-1))
    window.bind("<Right>", lambda _event: step(1))
    window.bind("<F5>", lambda _event: on_refresh())
    window.bind("<Escape>", lambda _event: window.destroy())
    show()
    return window, show
