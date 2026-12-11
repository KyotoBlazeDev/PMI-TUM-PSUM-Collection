"""Segmented readout for a single battery measurement."""

import tkinter as tk


class Gauge(tk.Canvas):
    def __init__(self, parent, *, background, track, height, gap):
        super().__init__(parent, height=height, bg=background, highlightthickness=0)
        self.track = track
        self.gap = gap
        self.value = None
        self.color = track
        self.bind('<Configure>', self.redraw)

    def set(self, value, color):
        self.value = value
        self.color = color
        self.redraw()

    def redraw(self, event=None):
        self.delete('all')
        width = self.winfo_width()
        segments = 20
        if width < segments * (self.gap + 1):
            return
        inset = max(1, self.gap // 2)
        bottom = self.winfo_height() - inset
        lit = 0 if self.value is None else min(segments, max(0, round(self.value / 5)))
        for index in range(segments):
            left = round(index * width / segments)
            right = round((index + 1) * width / segments) - self.gap
            self.create_rectangle(
                left, inset, right, bottom, width=0,
                fill=self.color if index < lit else self.track,
            )
