"""Short, browsable usage tips with the Serviam mascot."""

from __future__ import annotations

from math import ceil
from pathlib import Path
import tkinter as tk

from psum.gui.dashboard import BACKGROUND, CREAM, DEEP, MUTED, ORANGE, PANEL, display_scale


MASCOT = Path(__file__).resolve().parents[1] / "assets" / "Serviam_robot_mascot.png"
TIPS = (
    ("KNOW THE SOURCE", "Live charge comes from Windows. Lenovo snapshots are saved vendor-cache observations."),
    ("UNKNOWN IS USEFUL", "A missing temperature or voltage means the firmware did not provide a trustworthy reading."),
    ("CHECK STORED BATTERIES", "Use Battery Storage for physical inspections. F7 Alerts shows checks due soon or overdue."),
    ("KEEP YOUR EVIDENCE", "Back up the PSUM database before moving to another PC or changing its storage."),
)


class TipFlashcards(tk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, bg=PANEL, highlightbackground=MUTED, highlightthickness=1)
        self.index = 0
        scale = display_scale(self)
        self.configure(padx=round(10 * scale), pady=round(7 * scale))
        self._mascot: tk.PhotoImage | None = None
        try:
            original = tk.PhotoImage(file=str(MASCOT))
            factor = max(1, ceil(original.width() / (105 * scale)),
                         ceil(original.height() / (115 * scale)))
            self._mascot = original.subsample(factor, factor)
        except tk.TclError:
            pass
        if self._mascot is not None:
            tk.Label(self, image=self._mascot, bg=PANEL).pack(side="left", padx=(0, 12))
        content = tk.Frame(self, bg=PANEL)
        content.pack(side="left", fill="both", expand=True)
        tk.Label(content, text="SERVIAM / TIP FLASHCARDS", bg=PANEL, fg=ORANGE,
                 font=("Consolas", 10, "bold"), anchor="w").pack(fill="x")
        self.title_label = tk.Label(content, bg=PANEL, fg=CREAM,
                                    font=("Consolas", 11, "bold"), anchor="w")
        self.title_label.pack(fill="x", pady=(5, 0))
        self.body_label = tk.Label(content, bg=PANEL, fg=CREAM,
                                   font=("Consolas", 10), anchor="w", justify="left",
                                   wraplength=620)
        self.body_label.pack(fill="x", pady=(3, 0))
        controls = tk.Frame(content, bg=PANEL)
        controls.pack(fill="x", pady=(7, 0))
        tk.Button(controls, text="◀", command=self.previous, bg=DEEP, fg=ORANGE,
                  activebackground=ORANGE, activeforeground=BACKGROUND,
                  relief="flat", font=("Consolas", 10, "bold")).pack(side="left")
        tk.Button(controls, text="▶", command=self.next, bg=DEEP, fg=ORANGE,
                  activebackground=ORANGE, activeforeground=BACKGROUND,
                  relief="flat", font=("Consolas", 10, "bold")).pack(side="left", padx=(6, 0))
        self.counter = tk.Label(controls, bg=PANEL, fg=MUTED,
                                font=("Consolas", 9), anchor="w")
        self.counter.pack(side="left", padx=(12, 0))
        self._show()

    def previous(self) -> None:
        self.index = (self.index - 1) % len(TIPS)
        self._show()

    def next(self) -> None:
        self.index = (self.index + 1) % len(TIPS)
        self._show()

    def _show(self) -> None:
        title, body = TIPS[self.index]
        self.title_label.configure(text=title)
        self.body_label.configure(text=body)
        self.counter.configure(text=f"{self.index + 1} / {len(TIPS)}")
