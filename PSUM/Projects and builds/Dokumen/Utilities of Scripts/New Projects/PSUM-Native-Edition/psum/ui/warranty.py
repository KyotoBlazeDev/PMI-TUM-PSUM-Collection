"""Dedicated Lenovo warranty window."""

from __future__ import annotations

from psum.analysis.warranty import (
    adp_agreement_url,
    format_warranty_date,
    warranty_remaining_label,
)
from psum.i18n import tr
from psum.privacy import show_id
from psum.ui.report import fmt
from psum.ui.widgets import (
    apply_theme_surface,
    bind_canvas_keyboard_scroll,
    bind_canvas_wheel,
    copyable_row,
)


def open_warranty_window(parent, warranty, *, show_ids: bool = False) -> None:
    import tkinter as tk

    window = tk.Toplevel(parent)
    window.title(tr("Lenovo warranty"))
    window.geometry("560x500")
    window.minsize(400, 300)
    window.transient(parent)

    # Pack actions first so they remain visible even when the window is small.
    actions = tk.Frame(window, padx=12, pady=8)
    actions.pack(side="bottom", fill="x")
    tk.Button(actions, text=tr("Close"), command=window.destroy).pack(side="right")

    tk.Label(
        window,
        text=tr("Lenovo warranty"),
        font="PSUMHeadingFont",
        padx=12, pady=8,
    ).pack(anchor="w")

    holder = tk.Frame(window)
    holder.pack(fill="both", expand=True, padx=8, pady=(0, 4))
    canvas = tk.Canvas(holder, highlightthickness=0)
    apply_theme_surface(canvas, window)
    scrollbar = tk.Scrollbar(holder, orient="vertical", command=canvas.yview)
    body = tk.Frame(canvas, padx=8, pady=8)
    body_id = canvas.create_window((0, 0), window=body, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)
    section_titles = []

    def sync_scroll(_event=None) -> None:
        canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.itemconfigure(body_id, width=canvas.winfo_width())
        wrap = max(180, canvas.winfo_width() - 32)
        for label in section_titles:
            label.configure(wraplength=wrap)

    body.bind("<Configure>", sync_scroll)
    canvas.bind("<Configure>", sync_scroll)
    bind_canvas_wheel(canvas)
    bind_canvas_keyboard_scroll(canvas)
    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    records = list(warranty or [])
    if not records:
        tk.Label(
            body,
            text=tr(
                "No Lenovo warranty records are currently available.\n"
                "Source checked: root\\Lenovo"
            ),
            justify="left",
        ).pack(anchor="w")
    for index, item in enumerate(records, 1):
        if item.source == "Lenovo_WarrantyInformation":
            # Product may embed a full serial number, so the dated summary
            # always uses a neutral privacy-safe heading.
            title = tr("Device warranty status")
        else:
            title = item.name or item.element or f"Warranty element #{index}"
        title_label = tk.Label(
            body,
            text=title,
            font="PSUMSectionFont",
            justify="left",
            wraplength=400,
        )
        section_titles.append(title_label)
        title_label.pack(
            anchor="w", pady=(0 if index == 1 else 12, 2)
        )
        remaining = warranty_remaining_label(item.end_date)
        agreement_url = adp_agreement_url(item.name, item.description)
        agreement = (
            f"[{tr('See Personal Computing Device Services Agreement')}]({agreement_url})"
            if agreement_url
            else None
        )
        fields = (
            ("Element", item.element),
            ("Type", item.warranty_type),
            ("Description", item.description),
            ("Reference", agreement),
            ("Warranty remaining", remaining),
            ("Lenovo status", item.status),
            ("Start", format_warranty_date(item.start_date, include_time=True)),
            ("End", format_warranty_date(item.end_date, include_time=True)),
            ("Service level", item.service_level),
            ("Provider", item.provider),
            ("Last update", format_warranty_date(item.last_update_time, include_time=True)),
            ("Serial", show_id(item.serial_number, show_ids)),
            ("Source", item.source),
        )
        for label, value in fields:
            if value not in (None, "", "N/A"):
                copyable_row(
                    body,
                    tr(label),
                    fmt(value),
                    wrap=label in {"Description", "Reference", "Warranty remaining"},
                    linkify=label in {"Description", "Reference"},
                )

    window.bind("<Escape>", lambda _event: window.destroy())
    window.focus_set()
