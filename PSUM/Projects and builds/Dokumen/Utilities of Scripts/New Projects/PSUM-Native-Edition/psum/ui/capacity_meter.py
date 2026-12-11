"""Live capacity layers adapted from PSUM Check Interrogation/battery_meter.py.

Colors and capacity bands match the extracted Vantage batteryCapacity utility.
This widget consumes normalized Wh telemetry; it never executes JavaScript.
"""

import math
import tkinter as tk

from psum.ui.widgets import apply_theme_surface, theme_colors, windows_high_contrast


def capacity_layers(current, full, design):
    if any(value is None for value in (current, full, design)):
        raise ValueError("Capacity telemetry unavailable")
    if not all(math.isfinite(value) for value in (current, full, design)):
        raise ValueError("Capacity telemetry unavailable")
    if full <= 0 or design <= 0 or current < 0 or current > full:
        raise ValueError("Capacity readings inconsistent")
    scale = max(full, design)
    health = full / design * 100
    section = "Good" if health >= 80 else "Fair" if health >= 40 else "Poor" if health >= 20 else "Critical"
    return (current / scale, full / scale, design / scale), section


class CapacityMeter(tk.Canvas):
    def __init__(self, parent, *, current=None, full=None, design=None,
                 state="Unknown", relative_units=False, uncertain=False):
        super().__init__(parent, height=145, highlightthickness=0)
        apply_theme_surface(self, parent.winfo_toplevel())
        self.values = (current, full, design)
        self.state = state
        self.relative_units = relative_units
        self.uncertain = uncertain
        self.bind("<Configure>", self.draw)

    def draw(self, _event=None):
        self.delete("all")
        _, foreground = theme_colors(self.winfo_toplevel())
        width = max(100, self.winfo_width())
        self.create_text(4, 12, text="Live battery capacity", anchor="w",
                         fill=foreground, font="PSUMSectionFont")
        try:
            if self.relative_units:
                raise ValueError("Capacity unavailable in Wh (relative units)")
            if self.uncertain:
                raise ValueError("Charge uncertain: gauge and energy disagree")
            ratios, section = capacity_layers(*self.values)
        except ValueError as error:
            self.create_text(4, 45, text=str(error), anchor="w", width=width-8,
                             fill=foreground, font="TkDefaultFont")
            self.create_text(4, 85, text=self.state, anchor="w", fill=foreground)
            return
        current, full, design = self.values
        colors = {"Good": ("#059669", "#34D399"),
                  "Fair": ("#EA580C", "#FB923C"),
                  "Poor": ("#DC2626", "#F87171"),
                  "Critical": ("#DC2626", "#F87171")}
        now_color, full_color = colors[section]
        design_color = "#CBD5E1"
        if windows_high_contrast():
            now_color, full_color, design_color = "SystemHighlight", "SystemGrayText", "SystemWindow"
        left, right = 4, width-4
        self.create_rectangle(left, 30, right, 44, fill=design_color, outline=foreground)
        for ratio, color in ((ratios[2], design_color), (ratios[1], full_color), (ratios[0], now_color)):
            if ratio > 0:
                self.create_rectangle(left+1, 31, left+1+(right-left-2)*ratio, 43, fill=color, outline="")
        for index, (label, value, color) in enumerate((
            ("Current charge", current, now_color),
            ("Full charge capacity", full, full_color),
            ("Original design capacity", design, design_color),
        )):
            y = 60 + index*20
            self.create_rectangle(4, y-4, 12, y+4, fill=color, outline=foreground)
            self.create_text(20, y, text=f"{label}: {value:.2f} Wh", anchor="w",
                             fill=foreground, font="TkDefaultFont")
        self.create_text(4, 128, text=f"{self.state} · Charge {current/full*100:.1f}% · Capacity {section} ({full/design*100:.1f}%)",
                         anchor="w", fill=foreground, font="TkDefaultFont")
