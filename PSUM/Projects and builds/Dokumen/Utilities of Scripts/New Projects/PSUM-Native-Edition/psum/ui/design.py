"""Independent PSUM styling informed by Cake's documented design principles."""

import tkinter.font as tkfont
from tkinter import ttk

from psum.ui.widgets import windows_high_contrast


SPACE = {"small": 8, "medium": 16, "large": 24}


def configure_device_theme(win):
    """Scope styles to the device window without changing the classic dashboard."""
    contrast = win.tk.call("tk", "windowingsystem") == "win32" and windows_high_contrast()
    colors = ({"canvas": "SystemButtonFace", "surface": "SystemWindow",
               "text": "SystemWindowText", "muted": "SystemWindowText",
               "accent": "SystemHighlight", "on_accent": "SystemHighlightText",
               "border": "SystemWindowText", "disabled": "SystemGrayText"}
              if contrast else
              {"canvas": "#edf1f4", "surface": "#ffffff", "text": "#202c38",
               "muted": "#526271", "accent": "#285a78", "on_accent": "#ffffff",
               "border": "#8a98a5", "disabled": "#526271"})
    available = {name.casefold(): name for name in tkfont.families(win)}
    family = next((available[name] for name in ("segoe ui", "arial") if name in available),
                  "TkDefaultFont")
    # Named fonts must remain alive while widgets use them.
    win._device_fonts = {
        role: tkfont.Font(root=win, family=family, size=size, weight=weight)
        for role, size, weight in (("body", 10, "normal"), ("title", 18, "bold"))
    }
    body = win._device_fonts["body"]
    style = ttk.Style(win)
    style.configure("Device.TFrame", background=colors["canvas"])
    style.configure("Device.TLabel", background=colors["canvas"], foreground=colors["text"], font=body)
    style.configure("Device.Status.TLabel", foreground=colors["muted"])
    style.configure("Device.TButton", padding=(16, 8), font=body,
                    background=colors["surface"], foreground=colors["text"], borderwidth=1)
    style.map("Device.TButton", background=[("active", colors["accent"])],
              foreground=[("disabled", colors["disabled"]), ("active", colors["on_accent"])])
    style.configure("Device.TNotebook", background=colors["canvas"], borderwidth=0)
    style.configure("Device.TNotebook.Tab", padding=(16, 8), font=body)
    style.map("Device.TNotebook.Tab", background=[("selected", colors["surface"])],
              foreground=[("selected", colors["text"])])
    style.configure("Device.TCombobox", padding=8, font=body,
                    fieldbackground=colors["surface"], foreground=colors["text"])
    style.map("Device.TCombobox", fieldbackground=[("readonly", colors["surface"])],
              foreground=[("readonly", colors["text"])])
    win.configure(background=colors["canvas"])
    return colors


def device_details(value, depth=0):
    """Present nested provider results as readable text, retaining every field."""
    indent = "  " * depth
    if isinstance(value, dict):
        if not value:
            return indent + "No fields reported"
        rows = []
        for key, item in value.items():
            label = str(key).replace("_", " ").capitalize()
            if isinstance(item, (dict, list)):
                rows.extend((f"{indent}{label}", device_details(item, depth + 1)))
            else:
                rows.append(f"{indent}{label}: {device_details(item)}")
        return "\n".join(rows)
    if isinstance(value, list):
        return "\n\n".join(device_details(item, depth) for item in value) if value else indent + "No records reported"
    if value is None:
        return indent + "Unavailable"
    if isinstance(value, bool):
        return indent + ("Yes" if value else "No")
    return indent + str(value)
