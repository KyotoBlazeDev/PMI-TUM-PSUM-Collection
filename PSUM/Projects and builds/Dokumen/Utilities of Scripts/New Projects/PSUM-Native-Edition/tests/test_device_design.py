from unittest.mock import patch

import pytest

from psum.ui.design import device_details


def test_details_preserve_errors_missing_values_and_false():
    text = device_details({"power_status": None, "battery": {
        "available": False, "error": "Provider unavailable", "data": []}})
    assert "Power status: Unavailable" in text
    assert "Available: No" in text
    assert "Error: Provider unavailable" in text
    assert "No records reported" in text


def test_device_view_theme_is_scoped_and_high_contrast():
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from psum.ui.widgets import configure_classic_theme
    from psum.ui.vantage_view import open_vantage_view
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(str(error))
    root.withdraw()
    try:
        configure_classic_theme(root)
        original = root.cget("background")
        with patch("psum.ui.vantage_view.threading.Thread"):
            open_vantage_view(root)
        win = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))
        root.update_idletasks()
        assert root.cget("background") == original
        assert ttk.Style(root).lookup("Device.TButton", "padding")
        assert win.winfo_reqwidth() > 0
        if root.tk.call("tk", "windowingsystem") == "win32":
            from psum.ui.design import configure_device_theme
            with patch("psum.ui.design.windows_high_contrast", return_value=True):
                colors = configure_device_theme(win)
            assert colors["surface"] == "SystemWindow"
            assert colors["text"] == "SystemWindowText"
    finally:
        root.destroy()
