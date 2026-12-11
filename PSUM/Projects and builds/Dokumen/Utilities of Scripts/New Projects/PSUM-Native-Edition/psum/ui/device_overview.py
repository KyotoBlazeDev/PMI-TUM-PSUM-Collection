"""Device identity card using the Windows power platform role."""

from pathlib import Path

from psum.models.system import SystemInfo
from psum.ui.widgets import copyable_row


def device_asset(role: str) -> str | None:
    return {
        "Mobile": "device-mobile.png",
        "Desktop": "device-desktop.png",
        "Workstation": "device-desktop.png",
        "Slate": "device-slate.png",
    }.get(role)


def device_overview(parent, system: SystemInfo | None) -> None:
    import tkinter as tk
    from tkinter import ttk

    system = system or SystemInfo()
    card = tk.Frame(parent)
    card.pack(fill="x", pady=(0, 12))
    tk.Label(card, text="Device overview", font="PSUMSectionFont").pack(anchor="w")
    ttk.Separator(card, orient="horizontal").pack(fill="x", pady=(0, 6))
    content = tk.Frame(card)
    content.pack(fill="x")
    artwork = tk.Label(content)
    artwork.pack(side="left", padx=(0, 12))
    asset = device_asset(system.platform_role)
    if asset:
        try:
            picture = tk.PhotoImage(master=parent, file=str(
                Path(__file__).resolve().parent.parent / "assets" / asset
            ))
            artwork.configure(image=picture)
            artwork.image = picture
        except (tk.TclError, OSError):
            artwork.configure(text="Computer", width=12)
    else:
        # Server and unspecified roles do not establish a consumer form factor.
        artwork.configure(text="Computer", width=12)
    details = tk.Frame(content)
    details.pack(side="left", fill="x", expand=True)
    model = " ".join(str(value).strip() for value in
                     (system.manufacturer, system.model) if value)
    copyable_row(details, "Model", model or "N/A", wrap=True)
    copyable_row(details, "Platform role", system.platform_role)
