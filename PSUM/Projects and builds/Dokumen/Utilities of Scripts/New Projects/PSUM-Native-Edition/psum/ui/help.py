"""Open PSUM's bundled, offline HTML help."""

from __future__ import annotations

import webbrowser
from pathlib import Path


HELP_PAGE = Path(__file__).resolve().parent.parent / "assets" / "help" / "index.html"


def open_help(parent=None) -> bool:
    """Open the local help page, with a small in-app fallback when unavailable."""
    if HELP_PAGE.is_file() and webbrowser.open(HELP_PAGE.as_uri()):
        return True
    if parent is not None:
        from tkinter import messagebox

        messagebox.showinfo(
            "PSUM help",
            "The bundled HTML help page could not be opened.\n\n"
            "Refresh reads battery data again. Click a battery icon for details. "
            "PSUM is read-only and does not change Windows power settings.",
            parent=parent,
        )
    return False
