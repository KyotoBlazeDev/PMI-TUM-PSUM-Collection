"""Exercise real Tk construction; skip only when Tk/display is unavailable."""
import pytest
from unittest.mock import patch


def test_classic_dashboard_and_dialogs():
    tk = pytest.importorskip("tkinter")
    tkfont = pytest.importorskip("tkinter.font")
    from psum.models.battery import example_battery
    from psum.ui.app import launch_gui
    from psum.ui.battery_info import open_battery_info
    from psum.ui.settings import open_settings
    from psum.ui.warranty import open_warranty_window
    from psum.ui.widgets import copyable_row, windows_high_contrast

    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(str(error))
    root.withdraw()
    battery = example_battery()

    def descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from descendants(child)

    try:
        with patch("tkinter.Tk", return_value=root), patch.object(root, "mainloop"), patch(
            "psum.ui.app.collect_windows_live_statuses", return_value=[]
        ):
            launch_gui(lambda: (battery, None, None, [], False, []))
        if root.tk.call("tk", "windowingsystem") == "win32":
            expected = "MS Sans Serif"
        else:
            available = {family.casefold() for family in tkfont.families(root)}
            expected = "Arial" if "arial" in available else "TkDefaultFont"
        assert tkfont.nametofont("TkDefaultFont", root=root).actual("family").casefold() == expected.casefold()
        if not (root.tk.call("tk", "windowingsystem") == "win32" and windows_high_contrast()):
            assert root.winfo_rgb(root.cget("background")) == root.winfo_rgb("#c0c0c0")
            sample_button = tk.Button(root, text="Classic")
            sample_entry = tk.Entry(root)
            assert sample_button.cget("relief") == "raised"
            assert int(sample_button.cget("borderwidth")) == 2
            assert sample_entry.cget("relief") == "sunken"
            assert int(sample_entry.cget("borderwidth")) == 2
            sample_button.destroy()
            sample_entry.destroy()
        open_battery_info(root, battery)
        open_settings(root, show_ids=False, on_apply=lambda value: None)
        open_warranty_window(root, [])
        from psum.ui.checkins import open_checkins
        from psum.ui.thresholds import open_threshold_comparison
        from psum.analysis.thresholds import ChargeThresholds
        from unittest.mock import Mock
        check_store = Mock()
        check_store.history.return_value = []
        comparison_settings = Mock()
        comparison_settings.load_thresholds.return_value = ChargeThresholds()
        open_checkins(root, lambda: battery, store=check_store)
        open_threshold_comparison(root, lambda: battery, settings=comparison_settings)
        root.update_idletasks()
        controls = list(descendants(root))
        assert any(w.winfo_class() == "Button" for w in controls)
        assert not any(w.winfo_class() in {"TButton", "TLabel", "TFrame", "TEntry", "TSpinbox", "TCheckbutton", "TScrollbar"} for w in controls)
        assert any(w.winfo_class() == "TProgressbar" for w in controls)
        assert not any(str(w.cget("text")).startswith("Failed:") for w in controls if "text" in w.keys())
        entry = copyable_row(root, "FCC", "36.38 Wh")
        assert entry.cget("state") == "readonly"
        entry.insert(0, "changed")
        assert entry.get() == "36.38 Wh"
        copy_menu = next(child for child in entry.winfo_children() if isinstance(child, tk.Menu))
        with patch("psum.ui.widgets.copy_to_clipboard") as copied:
            copy_menu.invoke(0)
            copied.assert_called_with(entry, "36.38 Wh")
            entry.selection_range(0, 5)
            copy_menu.invoke(0)
            copied.assert_called_with(entry, "36.38")

        from psum.ui.widgets import bind_canvas_wheel
        other_binding = root.bind("<MouseWheel>", lambda event: None, add="+")
        canvas = tk.Canvas(root)
        bind_canvas_wheel(canvas)
        assert other_binding in root.bind("<MouseWheel>")
        canvas.destroy()
        assert other_binding in root.bind("<MouseWheel>")
        root.unbind("<MouseWheel>", other_binding)
    finally:
        root.destroy()


def test_conflicting_gauge_is_prominent_on_dashboard():
    tk = pytest.importorskip("tkinter")
    from psum.models.battery import example_battery
    from psum.ui.app import launch_gui

    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(str(error))
    root.withdraw()
    battery = example_battery()
    battery.remaining_percentage = 100
    battery.remaining_capacity_wh = 9.75
    battery.full_charge_capacity_wh = 36.53
    try:
        with patch("tkinter.Tk", return_value=root), patch.object(root, "mainloop"), patch(
            "psum.ui.app.collect_windows_live_statuses", return_value=[]
        ):
            launch_gui(lambda: (battery, None, None, [], False, []))
        root.update_idletasks()
        labels = [
            str(widget.cget("text"))
            for widget in root.winfo_children()
            if isinstance(widget, tk.Label)
        ]
        assert any("Charge uncertain" in label and "100%" in label for label in labels)
        buttons = [
            child for parent in root.winfo_children() for child in parent.winfo_children()
            if isinstance(child, tk.Button)
        ]
        assert any("Charge uncertain" in str(button.cget("text")) for button in buttons)
    finally:
        root.destroy()
