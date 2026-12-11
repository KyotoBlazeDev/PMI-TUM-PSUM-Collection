"""Classic Tk dashboard with ttk progress indicators."""

from __future__ import annotations

from psum.analysis.health import analyze_health
from psum.analysis.power_status import summarize_power
from psum.analysis.quality import catalog_fields
from psum.analysis.resistance import calculate_load_resistance
from psum.analysis.live import AlertTracker, RuntimeSmoother, VoltageSagTracker
from psum.analysis.polling import LivePollCadence
from psum.config import SETTINGS
from psum.i18n import tr
from psum.privacy import show_id
from psum.collector import pack_label
from psum.collector.windows_wmi import (
    apply_live_to_packs,
    apply_windows_live,
    collect_windows_live_status,
    collect_windows_live_statuses,
)
from psum.collector.system_power import (
    apply_system_power_fallback,
    collect_system_power_status,
)
from psum.ui.battery_info import open_battery_info
from psum.ui.capacity_meter import CapacityMeter
from psum.ui.vantage_view import open_vantage_view
from psum.ui.diagnostic_summary import import_lenovo_diagnostics
from psum.ui.fortemedia_events import open_fortemedia_events
from psum.ui.icons import (
    ICON_UNKNOWN,
    authorized_service_warning,
    capacity_storage_warning,
    choose_battery_icon,
    icon_path,
)
from psum.ui.help import open_help
from psum.ui.settings import open_settings
from psum.ui.thresholds import open_threshold_comparison
from psum.ui.checkins import open_checkins
from psum.ui.teletext import open_teletext
from psum.ui.qr_repair import open_qr_repair
from psum.ui.warranty import open_warranty_window
from psum.ui.report import fmt, fmt_capacity
from psum.ui.widgets import (
    apply_theme_surface,
    configure_classic_theme,
    bind_canvas_keyboard_scroll,
    bind_canvas_wheel,
    copy_to_clipboard,
    copyable_row,
    lines_to_text,
    windows_high_contrast,
)


def _combined_fill(batteries) -> tuple[float | None, float | None, float | None]:
    remain = [pack.remaining_capacity_wh for pack in batteries if pack.remaining_capacity_wh is not None]
    fcc = [pack.full_charge_capacity_wh for pack in batteries if pack.full_charge_capacity_wh is not None]
    design = [pack.design_capacity_wh for pack in batteries if pack.design_capacity_wh is not None]
    remain_sum = sum(remain) if remain else None
    fcc_sum = sum(fcc) if fcc else None
    design_sum = sum(design) if design else None
    return remain_sum, fcc_sum, design_sum


def total_remaining_pct(packs, fallback=None) -> int | None:
    """Classic Power Meter total: remaining Wh / FCC Wh across packs."""
    remain_sum, fcc_sum, _design = _combined_fill(packs or [])
    if remain_sum is not None and fcc_sum:
        return int(round((remain_sum / fcc_sum) * 100))
    if fallback is not None and fallback.remaining_percentage is not None:
        return int(fallback.remaining_percentage)
    return None


def charge_disagreement_text(battery, health=None) -> str | None:
    """Describe a gauge/energy conflict without choosing which reading is right."""
    health = health or analyze_health(battery)
    if not health.percent_inconsistent:
        return None
    gauge = fmt(battery.remaining_percentage, suffix="%")
    remain = fmt(battery.remaining_capacity_wh, 2, " Wh")
    full = fmt(battery.full_charge_capacity_wh, 2, " Wh")
    return (
        f"Charge uncertain: reported gauge {gauge} conflicts with "
        f"remaining energy {remain} of {full}."
    )


def launch_gui(load_fn, show_ids: bool = False) -> None:
    import queue
    import threading

    try:
        import tkinter as tk
        from tkinter import ttk
    except ModuleNotFoundError as error:
        raise SystemExit(
            "Tkinter is not installed in this Python. "
            "On Windows use the official python.org installer (tcl/tk included). "
            f"Details: {error}"
        ) from error

    root = tk.Tk()
    configure_classic_theme(root)
    root.title("PSUM Native Edition")
    root.geometry("560x720")
    root.minsize(460, 400)

    def show_help() -> None:
        open_help(root)

    def show_about() -> None:
        about = tk.Toplevel(root)
        about.title(tr("About") + " PSUM Native Edition")
        about.geometry("520x330")
        about.transient(root)

        tk.Label(about, text=tr("About"), font="PSUMDialogTitleFont").pack(
            anchor="w", padx=14, pady=(14, 4)
        )
        tk.Label(
            about,
            text="PSUM Native Edition",
            font="PSUMSectionFont",
        ).pack(anchor="w", padx=14)
        tk.Label(
            about,
            text="Version 1.0 · Developed by KyotoBlazeDev",
        ).pack(anchor="w", padx=14, pady=(2, 0))
        tk.Label(
            about,
            text=(
                "PSUM Native Edition is an independent utility. It is not affiliated "
                "with, endorsed by, or supported by Lenovo. Information in this app "
                "is provided as-is and is not a substitute for official Lenovo support."
            ),
            wraplength=480,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(14, 8))
        tk.Label(
            about,
            text=(
                "Any issues or questions that require immediate assistance must be "
                "submitted to official Lenovo support."
            ),
            wraplength=480,
        ).pack(anchor="w", padx=14)
        tk.Label(
            about,
            text=(
                "Icon credits: battery and plug artwork is derived from Microsoft "
                "Windows 95 OSR2 resources via Windows 95 ALL ICONS v1.1 by "
                "Vovan29 (CC BY-NC-SA 3.0 pack). See THIRD_PARTY_NOTICES.md."
            ),
            wraplength=480,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(10, 0))
        support_link_options = {
            "text": "Lenovo Support",
            "cursor": "hand2",
            "takefocus": True,
            "underline": 0,
        }
        if not windows_high_contrast():
            support_link_options["foreground"] = "#0563C1"
        support_link = tk.Label(about, **support_link_options)
        support_link.pack(anchor="w", padx=14, pady=(2, 12))

        def open_lenovo_support(_event=None) -> None:
            import webbrowser

            webbrowser.open("https://support.lenovo.com/")

        support_link.bind("<Button-1>", open_lenovo_support)
        support_link.bind("<Return>", open_lenovo_support)
        support_link.bind("<space>", open_lenovo_support)
        about.bind("<Escape>", lambda _event: about.destroy())
        tk.Button(about, text=tr("Close"), command=about.destroy).pack(
            anchor="e", padx=14, pady=(0, 14)
        )
        # Keep the fixed dialog requested by the UI while allowing larger
        # system text to expand its height instead of clipping controls.
        about.update_idletasks()
        about.geometry(f"520x{max(330, about.winfo_reqheight())}")
        about.resizable(False, False)

    root.bind("<F1>", lambda _event: show_help())

    header_area = tk.Frame(root)
    header_area.pack(fill="x", padx=12, pady=(10, 0))
    header_area.columnconfigure(1, weight=1)
    tk.Label(header_area, text="").grid(row=0, column=0, sticky="w")
    header = tk.Label(
        header_area,
        text="POWER SIMPLE UTILITY MANAGEMENT",
        font="PSUMHeadingFont",
    )
    header.grid(row=0, column=1)
    tk.Label(root, text="Native Edition").pack(pady=(0, 0))

    show_details = tk.BooleanVar(value=True)
    show_ids_var = tk.BooleanVar(value=show_ids)

    pack_bar = tk.Frame(root)
    pack_bar.pack(fill="x", padx=12, pady=(8, 0))
    hint_slot = tk.Frame(root)
    hint_slot.pack(fill="x", padx=12, pady=(2, 0))
    pack_hint = tk.Label(
        hint_slot,
        text=tr("Click an individual battery for more information."),
    )
    charge_warning = tk.Label(root, text="", anchor="w", justify="left", wraplength=520)
    charge_warning.pack(fill="x", padx=12, pady=(2, 0))
    pack_photo = {"imgs": []}
    pack_widgets = {"buttons": [], "live": None, "bar": None, "bar_label": None, "hint": pack_hint}
    snapshot = {
        "battery": None,
        "health": None,
        "batteries": [],
        "selected": 0,
        "odometer": None,
        "system": None,
        "policy": None,
        "live": True,
        "copy_rows": [],
        "smoothed_time": None,
        "sag_mohm": None,
        "service_warnings_shown": set(),
        "warranty": [],
    }
    runtime_smoother = RuntimeSmoother()
    sag_tracker = VoltageSagTracker()
    alert_tracker = AlertTracker()
    live_results = queue.SimpleQueue()
    live_job = {"running": False}
    poll_cadence = LivePollCadence()
    teletext = {"window": None, "show": None}

    def refresh_teletext() -> None:
        window = teletext["window"]
        if window is not None and window.winfo_exists():
            teletext["show"]()

    def show_teletext() -> None:
        window = teletext["window"]
        if window is not None and window.winfo_exists():
            window.lift()
            window.focus_set()
            return
        teletext["window"], teletext["show"] = open_teletext(root, snapshot, render)

    def current_pack():
        packs = snapshot.get("batteries") or []
        if not packs:
            return snapshot.get("battery")
        index = snapshot.get("selected") or 0
        if index >= len(packs):
            index = 0
        return packs[index]

    def update_charge_warning() -> None:
        battery = current_pack()
        warning = charge_disagreement_text(battery, snapshot.get("health")) if battery else None
        charge_warning.configure(text=f"Warning: {warning}" if warning else "")

    def select_battery(index: int = 0) -> None:
        from tkinter import messagebox

        packs = snapshot.get("batteries") or []
        if not packs:
            status.configure(text="No battery data yet")
            return
        snapshot["selected"] = index
        snapshot["sag_mohm"] = None
        battery = packs[index]
        snapshot["battery"] = battery
        snapshot["health"] = analyze_health(battery)
        update_charge_warning()
        service_warning = authorized_service_warning(battery)
        warning_key = battery.battery_id if battery.battery_id is not None else index
        warnings_shown = snapshot["service_warnings_shown"]
        if service_warning and warning_key not in warnings_shown:
            warnings_shown.add(warning_key)
            messagebox.showwarning(
                "Battery service recommended",
                service_warning,
                parent=root,
            )
        open_battery_info(
            root,
            battery,
            snapshot["health"],
            show_ids=bool(show_ids_var.get()),
            pack_index=index,
            on_refresh=lambda: (current_pack(), analyze_health(current_pack())),
        )
        status.configure(text=f"{pack_label(battery, index)} information")

    pack_live = tk.Label(pack_bar, text="")
    pack_widgets["live"] = pack_live

    def _decorate_pack_button(button, battery, index) -> None:
        meter = summarize_power(battery)
        uncertain = analyze_health(battery).percent_inconsistent
        charge_label = "Charge uncertain" if uncertain else fmt(meter.remaining_pct, suffix="%")
        label = f"{pack_label(battery, index)}  {charge_label}"
        storage_warning = capacity_storage_warning(battery)

        def show_pack_hint(_event=None) -> None:
            message = storage_warning or "Click this battery for more information."
            pack_hint.configure(text=message)
            if storage_warning:
                status.configure(text=storage_warning)

        def restore_pack_hint(_event=None) -> None:
            pack_hint.configure(text=tr("Click an individual battery for more information."))

        button.bind("<Enter>", show_pack_hint)
        button.bind("<Leave>", restore_pack_hint)
        if windows_high_contrast():
            button.configure(text=label, image="")
            return
        icon_file = icon_path(ICON_UNKNOWN) if uncertain else choose_battery_icon(battery, meter)
        try:
            image = tk.PhotoImage(file=str(icon_file))
            if index < len(pack_photo["imgs"]):
                pack_photo["imgs"][index] = image
            else:
                pack_photo["imgs"].append(image)
            button.configure(text=label, image=image, compound="left")
        except Exception:
            button.configure(text=label, image="")

    def paint_icons() -> None:
        packs = snapshot.get("batteries") or []
        pack_live.pack_forget()
        details = bool(show_details.get())
        pack_hint.pack_forget()
        if not details:
            for button in pack_widgets["buttons"]:
                button.pack_forget()
            pack_live.pack(side="left")
            if packs:
                meter = summarize_power(current_pack())
                pack_live.configure(text=f"{meter.state} · {meter.source}")
            else:
                pack_live.configure(text="")
            return
        if len(pack_widgets["buttons"]) != len(packs):
            for button in pack_widgets["buttons"]:
                button.destroy()
            pack_widgets["buttons"] = []
            pack_photo["imgs"] = []
            for index, battery in enumerate(packs):
                button = tk.Button(
                    pack_bar,
                    command=lambda i=index: select_battery(i),
                )
                pack_widgets["buttons"].append(button)
                _decorate_pack_button(button, battery, index)
        else:
            for index, battery in enumerate(packs):
                _decorate_pack_button(pack_widgets["buttons"][index], battery, index)
        for button in pack_widgets["buttons"]:
            button.pack(side="left", padx=(0, 6))
        pack_live.pack(side="left", padx=8)
        pack_hint.pack(anchor="w")
        if packs:
            meter = summarize_power(current_pack())
            extra = f" · {len(packs)} packs" if len(packs) > 1 else ""
            pack_live.configure(text=f"{meter.state} · {meter.source}{extra}")
        else:
            pack_live.configure(text="")

    warn_box = tk.Text(root, height=3, wrap="word", relief="flat")
    apply_theme_surface(warn_box, root)
    warn_box.pack(fill="x", padx=12, pady=8)

    def _warn_keys(event):
        if event.keysym.lower() in {"c", "a"} and event.state & 0x4:
            return None
        if event.keysym in {"Left", "Right", "Up", "Down", "Home", "End", "Next", "Prior", "Shift_L", "Shift_R", "Control_L", "Control_R"}:
            return None
        return "break"

    warn_box.bind("<Key>", _warn_keys)

    status = tk.Label(root, text=tr("Ready"), relief="sunken", anchor="w")
    status.pack(fill="x", side="bottom")


    holder = tk.Frame(root)
    holder.pack(fill="both", expand=True, padx=8)

    canvas = tk.Canvas(holder, highlightthickness=0)
    apply_theme_surface(canvas, root)
    scroll = tk.Scrollbar(holder, orient="vertical", command=canvas.yview)
    body = tk.Frame(canvas, padx=12, pady=12)
    body_id = canvas.create_window((0, 0), window=body, anchor="nw")
    canvas.configure(yscrollcommand=scroll.set)

    def _sync_scroll(_event=None) -> None:
        canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.itemconfigure(body_id, width=canvas.winfo_width())

    body.bind("<Configure>", _sync_scroll)
    canvas.bind("<Configure>", _sync_scroll)

    bind_canvas_wheel(canvas)
    bind_canvas_keyboard_scroll(canvas)
    canvas.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    def row(parent, label: str, value: str, warning: bool = False):
        text = value
        if warning and not str(value).lower().startswith("warning"):
            text = f"Warning: {value}"
        snapshot.setdefault("copy_rows", []).append((label, text))
        return copyable_row(parent, label, value, warning=warning)

    def _draw_meter_bar(parent, pct: int | None, charging: bool) -> None:
        frame = tk.Frame(parent)
        frame.pack(fill="x", pady=(8, 4))
        bar = ttk.Progressbar(frame, maximum=100, mode="determinate")
        bar.pack(fill="x")
        value = 0 if pct is None else max(0, min(100, pct))
        bar["value"] = value
        charge_note = "  (charging)" if charging else ""
        label = tk.Label(frame, text=f"{fmt(pct, suffix='%')}{charge_note}", anchor="center")
        label.pack(fill="x", pady=(4, 0))
        pack_widgets["bar"] = bar
        pack_widgets["bar_label"] = label

    def paint_view(preserve_scroll: bool = False) -> None:
        scroll_position = canvas.yview()[0] if preserve_scroll else 0.0
        for child in body.winfo_children():
            child.destroy()
        pack_widgets["bar"] = None
        pack_widgets["bar_label"] = None
        snapshot["copy_rows"] = []
        packs = snapshot.get("batteries") or []
        battery = snapshot.get("battery")
        health = snapshot.get("health")
        odometer = snapshot.get("odometer")
        system = snapshot.get("system")
        policy = snapshot.get("policy")
        if battery is None:
            return
        update_charge_warning()
        meter = summarize_power(battery)
        total_pct = total_remaining_pct(packs, battery)
        charging = meter.state == "Charging"
        paint_icons()

        meter_packs = packs or [battery]
        capacities = _combined_fill(meter_packs) if not show_details.get() else (
            battery.remaining_capacity_wh, battery.full_charge_capacity_wh, battery.design_capacity_wh
        )
        complete = all(all(value is not None for value in (
            pack.remaining_capacity_wh, pack.full_charge_capacity_wh, pack.design_capacity_wh
        )) for pack in meter_packs) if not show_details.get() else True
        capacity_view = CapacityMeter(
            body, current=capacities[0] if complete else None,
            full=capacities[1] if complete else None, design=capacities[2] if complete else None,
            state=meter.state,
            relative_units=any(pack.relative_units for pack in meter_packs) if not show_details.get() else battery.relative_units,
            uncertain=any(analyze_health(pack).percent_inconsistent for pack in meter_packs)
                      if not show_details.get() else analyze_health(battery).percent_inconsistent,
        )
        capacity_view.pack(fill="x", pady=(4, 8))

        tk.Label(body, text=tr("Power status"), font="PSUMSectionFont").pack(anchor="w")
        ttk.Separator(body, orient="horizontal").pack(fill="x", pady=(0, 6))
        row(body, tr("Current power source"), tr(meter.source))
        for warning in meter.warnings:
            row(body, "Warning", warning, True)
        if not show_details.get():
            row(
                body,
                "Total power remaining",
                f"{fmt(total_pct, suffix='%')}" + (" (charging)" if charging else ""),
            )
            _draw_meter_bar(body, total_pct, charging)
            canvas.update_idletasks()
            canvas.yview_moveto(scroll_position)
            return

        row(body, tr("Battery state"), tr(meter.state))
        row(body, tr("Battery remaining"), fmt(meter.remaining_pct, suffix="%"))
        row(body, tr("Power"), fmt(meter.power_w, 2, " W"))
        row(
            body,
            tr("Battery saver"),
            "On" if battery.battery_saver else "Off" if battery.battery_saver is False else "Unknown",
        )
        time_tag = "" if meter.estimated_time_origin == "measured" else f" [{meter.estimated_time_origin.upper()}]"
        row(body, tr("Estimated time"), f"{meter.estimated_time}{time_tag}")
        if snapshot.get("smoothed_time"):
            row(body, "Smoothed runtime", f"{snapshot['smoothed_time']} [DERIVED]")
        row(body, tr("Packs"), str(len(packs)))
        if len(packs) > 1:
            remain_sum, fcc_sum, design_sum = _combined_fill(packs)
            row(body, "Combined energy", fmt(remain_sum, 2, " Wh"))
            row(body, "Combined full charge", fmt(fcc_sum, 2, " Wh"))
            row(body, "Combined design", fmt(design_sum, 2, " Wh"))
            row(body, "Showing", pack_label(battery, snapshot.get("selected") or 0))

        tk.Label(body, text=tr("Battery alerts / policy"), font="PSUMSectionFont").pack(
            anchor="w", pady=(12, 0)
        )
        alerts = SETTINGS.alerts
        row(body, tr("Low battery"), f"{alerts.low_battery_pct}% (display only)")
        row(body, tr("Critical battery"), f"{alerts.critical_battery_pct}% (display only)")
        row(body, tr("Health warning"), f"{alerts.health_warning_pct:.0f}% capacity health")
        row(body, tr("Health critical"), f"{alerts.health_critical_pct:.0f}% capacity health")
        row(body, "Temperature advisory", f"{alerts.elevated_battery_temperature_c:g} °C (PSUM threshold)")
        row(body, tr("Notify"), alerts.notify)

        tk.Label(body, text=tr("Battery state"), font="PSUMSectionFont").pack(
            anchor="w", pady=(12, 0)
        )
        row(body, "Reported gauge", fmt(battery.remaining_percentage, suffix="%"))
        row(body, "Remaining", fmt_capacity(battery.remaining_capacity_wh, battery.design_voltage_v))
        row(body, "Full charge", fmt_capacity(battery.full_charge_capacity_wh, battery.design_voltage_v))
        row(body, "Design", fmt_capacity(battery.design_capacity_wh, battery.design_voltage_v))
        row(body, "Energy fill", fmt(health.implied_charge_pct, 1, "%") if health else "N/A")
        if health and health.percent_inconsistent:
            row(body, "Warning", health.uncertainty_reason, True)
        row(
            body,
            "Capacity health",
            f"{fmt(health.capacity_health_pct, 2, '%')} [{health.capacity_class or 'N/A'}]"
            if health
            else "N/A",
        )
        row(body, "Lenovo health", fmt(health.lenovo_health) if health else "N/A")
        row(body, "Cycles", fmt(battery.cycle_count))
        row(body, "Temperature", fmt(battery.temperature_c, 1, " °C"))
        row(body, "Power", fmt(battery.wattage, 2, " W"))
        if battery.relative_units:
            row(
                body,
                "Telemetry units",
                "Relative; Wh/W calculations disabled for safety",
                True,
            )
        load = calculate_load_resistance(battery.voltage, battery.wattage)
        if load.ohms is None:
            row(body, "Load resistance", "N/A")
        else:
            row(body, "Current", f"{load.current_a:.3f} A [DERIVED]")
            row(body, "Load resistance", f"{load.ohms:.3f} Ω [DERIVED]")
        row(body, "Internal Ri", "unavailable (need load ΔV/ΔI)")
        if snapshot.get("sag_mohm") is not None:
            row(body, "Voltage-sag Ri", f"{snapshot['sag_mohm']:.1f} mΩ [ESTIMATED]")
        row(body, "Status", fmt(battery.status))
        row(body, "Chemistry", fmt(battery.device_chemistry))
        row(body, "Barcode", fmt(battery.barcode))
        row(body, "Serial", show_id(battery.serial_number, bool(show_ids_var.get())))
        row(body, "Firmware", fmt(battery.firmware_version))
        row(body, "Adapter", fmt(battery.adapter))
        row(body, "Source", fmt(battery.source))
        row(body, "Access", "read-only query")
        row(body, "Learn more", SETTINGS.lenovo_battery_help_url)
        if policy is not None:
            enabled = policy.wmi_battery_enabled
            state = "on" if enabled else "off" if enabled is False else "unknown"
            row(body, "Vantage policy", f"wmi-battery {state}")
            row(body, "Schedule", f"{fmt(policy.schedule_type_label)} {fmt(policy.schedule_time)}")
            row(body, "Timing", "Vantage internal clock")
            row(body, "PSUM query", fmt(policy.psum_queried_at))
        if odometer:
            tk.Label(body, text="Odometer", font="PSUMSectionFont").pack(anchor="w", pady=(10, 0))
            row(body, "System ID", show_id(odometer.system_id, bool(show_ids_var.get())))
            row(body, "CPU uptime", fmt(odometer.cpu_uptime))
        canvas.update_idletasks()
        canvas.yview_moveto(scroll_position)

    def render() -> None:
        status.configure(text="Reading WMI…")
        root.update_idletasks()
        try:
            packed = load_fn()
            battery, odometer, system, errors, live, warnings = packed[:6]
            policy = packed[6] if len(packed) > 6 else None
            packs = list(packed[7]) if len(packed) > 7 and packed[7] else [battery]
            warranty = list(packed[8]) if len(packed) > 8 and packed[8] else []
            health = analyze_health(battery)
            battery.quality = catalog_fields(battery, health)
        except Exception as error:
            status.configure(text=f"Failed: {error}")
            return

        notes = list(warnings or [])
        notes.extend(errors or [])
        warn_box.delete("1.0", "end")
        if notes:
            warn_box.insert("1.0", "\n".join(f"Warning: {note}" for note in notes))
        else:
            warn_box.insert("1.0", "No SIF/Vantage warnings.")

        try:
            lives = collect_windows_live_statuses()
            if lives:
                apply_live_to_packs(packs, lives)
        except Exception:
            lives = []
        snapshot["batteries"] = packs
        if snapshot.get("selected", 0) >= len(packs):
            snapshot["selected"] = 0
        snapshot["battery"] = packs[snapshot["selected"]] if packs else battery
        snapshot["health"] = analyze_health(snapshot["battery"])
        snapshot["odometer"] = odometer
        snapshot["system"] = system
        snapshot["policy"] = policy
        snapshot["warranty"] = warranty
        snapshot["live"] = live
        paint_view()
        refresh_teletext()
        tag = "live WMI" if live else "live data unavailable"
        status.configure(text=f"Updated ({tag})")

    def copy_report() -> None:
        rows = list(snapshot.get("copy_rows") or [])
        copy_to_clipboard(root, lines_to_text(rows, "PSUM Native Edition"))
        status.configure(text="Copied report to clipboard")

    menubar = tk.Menu(root, tearoff=False)
    file_menu = tk.Menu(menubar, tearoff=False)
    file_menu.add_command(label=tr("Refresh"), accelerator="F5", command=render)
    file_menu.add_command(label=tr("Copy"), accelerator="Ctrl+Shift+C", command=copy_report)
    file_menu.add_separator()
    file_menu.add_command(label=tr("Close"), accelerator="Alt+F4", command=root.destroy)
    menubar.add_cascade(label=tr("File"), underline=0, menu=file_menu)

    view_menu = tk.Menu(menubar, tearoff=False)
    view_menu.add_command(label="Vantage view...", command=lambda: open_vantage_view(root))
    view_menu.add_command(label="Teletext mode...", command=show_teletext)
    view_menu.add_separator()
    view_menu.add_checkbutton(
        label=tr("Show details for each battery"), variable=show_details, command=paint_view,
    )
    view_menu.add_command(
        label=tr("Warranty"),
        command=lambda: open_warranty_window(
            root, snapshot.get("warranty") or [], show_ids=bool(show_ids_var.get()),
        ),
    )
    menubar.add_cascade(label=tr("View"), underline=0, menu=view_menu)

    tools_menu = tk.Menu(menubar, tearoff=False)
    tools_menu.add_command(
        label="Check-ins and shared history...",
        command=lambda: open_checkins(root, lambda: snapshot.get("battery")),
    )
    tools_menu.add_command(
        label="Charge threshold comparison...",
        command=lambda: open_threshold_comparison(root, lambda: snapshot.get("battery")),
    )
    tools_menu.add_command(
        label=tr("Diagnostics HTML") + "...",
        command=lambda: import_lenovo_diagnostics(
            root, on_status=lambda message: status.configure(text=message)
        ),
    )
    tools_menu.add_command(
        label=tr("Fortemedia Guard Events") + "...",
        command=lambda: open_fortemedia_events(root),
    )
    tools_menu.add_command(
        label=tr("Battery Repair QR") + "...",
        command=lambda: open_qr_repair(root),
    )
    tools_menu.add_separator()
    tools_menu.add_command(
        label=tr("Settings") + "...",
        command=lambda: open_settings(
            root,
            show_ids=show_ids_var,
            on_apply=paint_view,
        ),
    )
    menubar.add_cascade(label=tr("Tools"), underline=0, menu=tools_menu)
    help_menu = tk.Menu(menubar, tearoff=False)
    help_menu.add_command(label=tr("Help"), accelerator="F1", command=show_help)
    help_menu.add_separator()
    help_menu.add_command(label=tr("About") + "...", command=show_about)
    menubar.add_cascade(label=tr("Help"), underline=0, menu=help_menu)
    root.configure(menu=menubar)
    root.bind("<F5>", lambda _e: render())
    root.bind("<Control-Shift-C>", lambda _e: copy_report())
    root.bind("<Control-Shift-c>", lambda _e: copy_report())

    def apply_live_result(lives) -> None:
        packs = snapshot.get("batteries") or []
        battery = current_pack()
        if battery is None:
            return
        try:
            if lives:
                if packs:
                    apply_live_to_packs(packs, lives)
                else:
                    apply_windows_live(battery, lives[0])
                # WMI providers can resume at different speeds after sleep or
                # hibernation.  BatteryStatus may therefore produce a row
                # before Win32_Battery has restored its gauge, or with its
                # power flags still unknown.  GetSystemPowerStatus is an
                # independent aggregate source and safely fills only those
                # missing fields for a single physical pack.
                if len(packs) == 1:
                    apply_system_power_fallback(
                        packs[0], collect_system_power_status()
                    )
                paint_icons()
                shown = current_pack() or battery
                shown_meter = summarize_power(shown)
                snapshot["smoothed_time"] = runtime_smoother.update(
                    shown_meter.state, shown.remaining_capacity_wh, shown.wattage
                )
                snapshot["sag_mohm"] = sag_tracker.update(
                    shown.voltage, shown.wattage,
                    state=shown_meter.state,
                    pack_key=(snapshot.get("selected"), shown.battery_id, shown.serial_number),
                )
                new_alert = alert_tracker.update(
                    shown.remaining_percentage,
                    SETTINGS.alerts.low_battery_pct,
                    SETTINGS.alerts.critical_battery_pct,
                )
                snapshot["health"] = analyze_health(shown)
                update_charge_warning()
                paint_view(preserve_scroll=True)
                total_pct = total_remaining_pct(packs, shown)
                if pack_widgets.get("bar") is not None and total_pct is not None:
                    pack_widgets["bar"]["value"] = max(0, min(100, total_pct))
                if pack_widgets.get("bar_label") is not None:
                    charge_note = "  (charging)" if summarize_power(shown).state == "Charging" else ""
                    pack_widgets["bar_label"].configure(
                        text=f"{fmt(total_pct, suffix='%')}{charge_note}"
                    )
                status.configure(
                    text=(
                        "Live Windows WMI  "
                        f"{fmt(shown.remaining_percentage, suffix='%')}  "
                        f"{shown_meter.state}"
                    )
                )
                if new_alert:
                    status.configure(text=f"{new_alert.title()} battery: {shown.remaining_percentage}%")
                if snapshot["health"].percent_inconsistent:
                    status.configure(text="Charge uncertain: reported gauge conflicts with remaining energy")
                refresh_teletext()
            else:
                if packs:
                    apply_live_to_packs(packs, [])
                if len(packs) == 1:
                    apply_system_power_fallback(battery, collect_system_power_status())
                snapshot["smoothed_time"] = None
                snapshot["sag_mohm"] = None
                sag_tracker.update(None, None)
                snapshot["health"] = analyze_health(current_pack())
                update_charge_warning()
                paint_view(preserve_scroll=True)
                paint_icons()
                refresh_teletext()
        except Exception:
            pass

    def collect_live_worker() -> None:
        """Perform potentially slow COM calls without blocking Tk's event loop."""
        pythoncom = None
        try:
            try:
                import pythoncom as imported_pythoncom

                pythoncom = imported_pythoncom
                pythoncom.CoInitialize()
            except (ImportError, OSError):
                pythoncom = None
            lives = collect_windows_live_statuses()
        except Exception:
            lives = []
        finally:
            if pythoncom is not None:
                pythoncom.CoUninitialize()
        live_results.put(lives)

    def tick_live() -> None:
        if not root.winfo_exists():
            return
        if live_job["running"]:
            try:
                lives = live_results.get_nowait()
            except queue.Empty:
                root.after(poll_cadence.result_check_ms, tick_live)
                return
            live_job["running"] = False
            poll_cadence.completed(bool(lives))
            apply_live_result(lives)
            root.after(poll_cadence.delay_ms(root.state() == "iconic"), tick_live)
            return
        if current_pack() is None:
            root.after(poll_cadence.delay_ms(root.state() == "iconic"), tick_live)
            return
        live_job["running"] = True
        threading.Thread(target=collect_live_worker, daemon=True).start()
        root.after(poll_cadence.result_check_ms, tick_live)

    render()
    root.after(poll_cadence.delay_ms(root.state() == "iconic"), tick_live)
    root.mainloop()
