"""Battery #1 detail window. Inspired by classic Power Meter info, not a clone."""

from __future__ import annotations

from psum.analysis.health import HealthReport
from psum.analysis.power_status import PowerStatus, summarize_power
from psum.models.battery import BatteryData
from psum.privacy import show_id
from psum.ui.report import fmt, fmt_capacity
from psum.ui.widgets import (
    apply_theme_surface,
    bind_canvas_keyboard_scroll,
    bind_canvas_wheel,
    bind_dialog_keys,
    copy_to_clipboard,
    copyable_row,
    lines_to_text,
)


def battery_unique_id(battery: BatteryData, show_ids: bool = False) -> str:
    """Build the conventional serial + manufacturer + device/FRU battery ID."""
    serial = str(battery.serial_number).strip() if battery.serial_number else ""
    manufacturer = str(battery.manufacturer).strip() if battery.manufacturer else ""
    device_name = str(battery.fru_part_number).strip() if battery.fru_part_number else ""

    if serial:
        shown_serial = show_id(serial, show_ids)
        return f"{shown_serial}{manufacturer}{device_name}"
    if battery.barcode:
        return str(battery.barcode).strip()
    return "N/A"


def alert_levels(battery: BatteryData) -> str:
    """Show manufacturer thresholds using the Windows field definitions."""
    if battery.relative_units:
        return "N/A"
    alert1 = battery.default_alert1_wh
    alert2 = battery.default_alert2_wh
    if alert1 is None and alert2 is None:
        return "N/A"
    warning = f"{alert2 * 1000:g} mWh" if alert2 is not None else "N/A"
    low = f"{alert1 * 1000:g} mWh" if alert1 is not None else "N/A"
    return f"Warning: {warning} / Low: {low}"


def detail_lines(
    battery: BatteryData,
    health: HealthReport | None = None,
    meter: PowerStatus | None = None,
    show_ids: bool = False,
) -> list[tuple[str, str]]:
    meter = meter or summarize_power(battery)
    pack = battery.battery_id if battery.battery_id is not None else 1
    rows = [
        ("Battery name", str(pack)),
        ("Unique ID", battery_unique_id(battery, show_ids=show_ids)),
        ("Chemistry", fmt(battery.device_chemistry)),
        ("Power state", f"{meter.source}, {meter.state}"),
        ("Time remaining", f"{meter.estimated_time} ({meter.estimated_time_origin})" if meter.estimated_time_origin != "unavailable" else "N/A"),
        ("Manufacturer", fmt(battery.manufacturer)),
        ("Device name / FRU", fmt(battery.fru_part_number)),
        ("Reported gauge", fmt(battery.remaining_percentage, suffix="%")),
        ("Current capacity", fmt_capacity(battery.remaining_capacity_wh, battery.design_voltage_v)),
        ("Full charge", fmt_capacity(battery.full_charge_capacity_wh, battery.design_voltage_v)),
        ("Design capacity", fmt_capacity(battery.design_capacity_wh, battery.design_voltage_v)),
        ("Design voltage", fmt(battery.design_voltage_v, 2, " V")),
        ("Voltage", fmt(battery.voltage, 2, " V")),
        ("Charge rate", fmt(battery.wattage, 2, " W")),
        ("Alert levels", alert_levels(battery)),
        ("Temperature", fmt(battery.temperature_c, 1, " °C")),
        ("Cycle count", fmt(battery.cycle_count)),
        ("Lenovo health", fmt(battery.lenovo_health or battery.battery_health)),
        (
            "Capacity health",
            f"{fmt(health.capacity_health_pct, 2, '%')} [{health.capacity_class}]"
            if health
            else "N/A",
        ),
        ("FRU", fmt(battery.fru_part_number)),
        ("Barcode", fmt(battery.barcode)),
        ("Serial", show_id(battery.serial_number, show_ids)),
        ("Manufactured", fmt(battery.manufacture_date)),
        ("First use", fmt(battery.first_use_date)),
        ("Firmware", fmt(battery.firmware_version)),
        ("Adapter", fmt(battery.adapter)),
        ("Source", fmt(battery.source)),
    ]
    if health and health.uncertainty_reason:
        rows.append(("Warning", health.uncertainty_reason))
    rows.extend(("Warning", warning) for warning in meter.warnings)
    return rows


def open_battery_info(
    parent,
    battery: BatteryData,
    health: HealthReport | None = None,
    show_ids: bool = False,
    on_refresh=None,
    pack_index: int = 0,
) -> None:
    from tkinter import ttk
    import tkinter as tk

    meter = summarize_power(battery)
    pack = battery.battery_id if battery.battery_id not in (None, 0) else pack_index + 1
    win = tk.Toplevel(parent)
    win.title(f"Detailed Information for Battery #{pack}")
    win.geometry("420x520")
    win.minsize(360, 320)
    win.transient(parent)

    tk.Label(win, text="Battery information", font="PSUMSectionFont").pack(
        anchor="w", padx=12, pady=(12, 4)
    )
    ttk.Separator(win, orient="horizontal").pack(fill="x", padx=12)

    holder = tk.Frame(win)
    holder.pack(fill="both", expand=True, padx=8, pady=8)
    canvas = tk.Canvas(holder, highlightthickness=0)
    apply_theme_surface(canvas, win)
    scroll = tk.Scrollbar(holder, orient="vertical", command=canvas.yview)
    body = tk.Frame(canvas)
    body_id = canvas.create_window((0, 0), window=body, anchor="nw")
    canvas.configure(yscrollcommand=scroll.set)

    def _sync(_event=None) -> None:
        canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.itemconfigure(body_id, width=canvas.winfo_width())

    body.bind("<Configure>", _sync)
    canvas.bind("<Configure>", _sync)
    bind_canvas_wheel(canvas)
    bind_canvas_keyboard_scroll(canvas)
    canvas.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    shown = {"rows": detail_lines(battery, health, show_ids=show_ids)}

    def fill(current: BatteryData, current_health: HealthReport | None) -> None:
        for child in body.winfo_children():
            child.destroy()
        shown["rows"] = detail_lines(current, current_health, show_ids=show_ids)
        for label, value in shown["rows"]:
            copyable_row(body, label, value)
        copyable_row(
            body,
            "Lenovo battery notice",
            "ATTENTION: Lenovo has no responsibility for the performance or safety "
            "of unauthorized batteries, and provides no warranties for failures "
            "or damage arising out of their use.",
            wrap=True,
        )

    fill(battery, health)

    buttons = tk.Frame(win)
    buttons.pack(fill="x", padx=12, pady=8)

    def refresh() -> None:
        if on_refresh is None:
            fill(battery, health)
            return
        packed = on_refresh()
        fill(packed[0], packed[1])

    def copy_details() -> None:
        copy_to_clipboard(win, lines_to_text(shown["rows"], win.title()))

    tk.Button(buttons, text="Refresh", command=refresh).pack(side="left")
    tk.Button(buttons, text="Copy", command=copy_details).pack(side="left", padx=8)
    tk.Button(buttons, text="OK", command=win.destroy).pack(side="right")
    bind_dialog_keys(win, on_refresh=refresh, on_copy=copy_details)
