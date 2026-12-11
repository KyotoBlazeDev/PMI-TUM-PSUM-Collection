"""A 40 × 25 presentation of the main window's existing telemetry."""
import tkinter as tk
from tkinter import ttk, font as tkfont
from textwrap import wrap

from psum.battery.telemetry import BatteryTelemetry
from psum.battery.health import calculate_health
from psum.battery.charging_state import charging_state
from psum.battery.cell_voltage import estimate_cell_group_voltage

PAGES = ("P100 Status", "P101 Pack", "P102 Health", "P103 Messages")


def page_lines(page: int, t: BatteryTelemetry | None) -> list[str]:
    if t is None:
        return ["NO BATTERY READING", "F5 requests the main PSUM refresh."]
    def value(item, suffix=""):
        return "--" if item is None else f"{item}{suffix}"
    def energy(item):
        return value(round(item / 1000, 2) if item is not None else None, " Wh")
    health = calculate_health(t)
    if page == 100:
        return ["BATTERY STATUS", "", f"Reported charge   {value(t.charge_percent, '%')}",
                f"State             {charging_state(t).value}",
                f"Remaining energy  {energy(t.remaining_capacity_mwh)}",
                f"Runtime           {value(t.estimated_runtime_min, ' min')}", "",
                "Gauge: Windows API (system aggregate)", "Energy: Windows WMI (matched pack)"]
    if page == 101:
        return ["BATTERY PACK", "", f"Name: {value(t.name)}", f"Maker: {value(t.manufacturer)}",
                f"Device: {value(t.device_name)}", f"Chemistry: {value(t.chemistry)}",
                f"Design capacity   {energy(t.design_capacity_mwh)}",
                f"Full capacity     {energy(t.full_charge_capacity_mwh)}",
                f"Cycle count       {value(t.cycle_count)}", "", "Source: Windows WMI; missing = --"]
    if page == 102:
        estimate = estimate_cell_group_voltage(t)
        lines = ["BATTERY HEALTH", "", f"Health            {value(health.percent, '%')}",
                 f"Assessment        {health.label}", f"Wear              {value(health.wear_percent, '%')}",
                 f"Temperature       {value(t.temperature_c, ' C')}",
                 f"Pack voltage      {value(t.voltage_mv / 1000 if t.voltage_mv is not None else None, ' V')}", ""]
        if estimate.average_voltage_v is not None:
            lines += ["ESTIMATED group average:", f"{estimate.average_voltage_v:.3f} V = pack / inferred groups"]
            if estimate.reference_source and estimate.reference_source.startswith('Cached Lenovo'):
                lines += ["Cached Lenovo design reference:", "freshness unknown; part-code matched."]
        else:
            lines += ["Group average unavailable:", estimate.reason]
        return lines + ["Individual voltages/imbalance unknown."]
    return ["SYSTEM MESSAGES", "", health.uncertainty_reason or "", t.voltage_warning or "",
            t.per_battery_issue or "", "Read-only view of the main dashboard.",
            "F5 uses its existing telemetry worker.", "-- means unavailable.",
            "Estimated voltage is a PSUM heuristic;", "it does not assess battery safety."]


def footer_page(x: float, width: float) -> int:
    return 100 + min(3, max(0, int(x / max(width / 4, 1))))


class TeletextWindow(tk.Toplevel):
    def __init__(self, master, telemetry, reading_time, on_refresh):
        super().__init__(master)
        self.title("PSUM Teletext")
        self.geometry("800x560")
        self.minsize(600, 430)
        self.telemetry, self.reading_time = telemetry, reading_time
        self.read_state = "CURRENT READING" if telemetry is not None else "WAITING FOR READING"
        self.page = 100
        controls = ttk.Frame(self, padding=4)
        controls.pack(fill="x")
        ttk.Button(controls, text="◀", width=3, command=lambda: self.step(-1)).pack(side="left")
        self.selected = tk.StringVar(value=PAGES[0])
        chooser = ttk.Combobox(controls, values=PAGES, textvariable=self.selected, state="readonly", width=17)
        chooser.pack(side="left", padx=4)
        chooser.bind("<<ComboboxSelected>>", lambda _event: self.choose(100 + PAGES.index(self.selected.get())))
        ttk.Button(controls, text="▶", width=3, command=lambda: self.step(1)).pack(side="left")
        ttk.Button(controls, text="Refresh (F5)", command=on_refresh).pack(side="right")
        self.canvas = tk.Canvas(self, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        family = "Bedstead" if "Bedstead" in tkfont.families(self) else "Consolas"
        self.face = tkfont.Font(self, family=family, size=-16)
        self.canvas.bind("<Configure>", lambda _event: self.render())
        self.canvas.bind("<Button-1>", self._click)
        for key, number in (("r", 100), ("g", 101), ("y", 102), ("b", 103)):
            self.bind(key, lambda _event, n=number: self.choose(n))
        self.bind("<Left>", lambda _event: self.step(-1))
        self.bind("<Right>", lambda _event: self.step(1))
        self.bind("<F5>", lambda _event: on_refresh())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.render()

    def choose(self, page):
        self.page = page
        self.selected.set(PAGES[page - 100])
        self.render()

    def step(self, direction):
        self.choose(100 + (self.page - 100 + direction) % 4)

    def update_reading(self, telemetry, reading_time, state="CURRENT READING"):
        self.telemetry, self.reading_time, self.read_state = telemetry, reading_time, state
        self.render()

    def _click(self, event):
        self.canvas.focus_set()
        if event.y >= self.canvas.winfo_height() * 24 / 25:
            self.choose(footer_page(event.x, self.canvas.winfo_width()))

    def render(self):
        canvas = self.canvas
        canvas.delete("all")
        width, height = max(canvas.winfo_width(), 1), max(canvas.winfo_height(), 1)
        cw, ch = width / 40, height / 25
        size = max(4, int(ch * .8))
        self.face.configure(size=-size)
        while size > 4 and (self.face.measure("M" * 40) > width or self.face.metrics("linespace") > ch):
            size -= 1
            self.face.configure(size=-size)
        def put(row, text, color="white", col=0):
            canvas.create_text(col * cw, row * ch, text=text[:40-col], anchor="nw", fill=color, font=self.face)
        canvas.create_rectangle(0, 0, width, 2 * ch, fill="#000080", outline="")
        put(0, f"P{self.page} PSUM / {self.read_state}", "#00ffff")
        put(1, f"ACQUIRED {self.reading_time or '--'} / F5 REFRESH")
        row = 3
        for line in page_lines(self.page, self.telemetry):
            for segment in wrap(line, width=38, break_long_words=True) or [""]:
                if row >= 23:
                    break
                put(row, segment, "#ffff00" if row == 3 else "white", 1)
                row += 1
        put(23, "R/G/Y/B PAGES   ARROWS MOVE   ESC CLOSE", "#00ffff")
        for index, (label, color, ink) in enumerate((("100 STATUS", "#ff0000", "white"),
                                                   ("101 PACK", "#00ff00", "black"),
                                                   ("102 HEALTH", "#ffff00", "black"),
                                                   ("103 MSGS", "#0000ff", "white"))):
            canvas.create_rectangle(index * width / 4, 24 * ch, (index+1) * width / 4, height,
                                    fill=color, outline="white" if self.page == 100+index else "")
            put(24, label, ink, index * 10)
