"""Friendly popup, same idea as VBScript MsgBox."""

from __future__ import annotations

import sys

from psum.analysis.health import HealthReport
from psum.analysis.power_status import summarize_power
from psum.config import SETTINGS
from psum.models.battery import BatteryData
from psum.privacy import show_id
from psum.ui.report import fmt, fmt_capacity


def format_dialog_text(
    battery: BatteryData,
    health: HealthReport,
    warnings: list[str] | None = None,
    show_ids: bool = False,
) -> str:
    class_label = health.capacity_class or "N/A"
    lines = [
        "POWER SIMPLE UTILITY MANAGEMENT",
        "Native Edition",
        "",
    ]
    if warnings:
        lines.append("WARNINGS")
        lines.extend(f"! {note}" for note in warnings)
        lines.append("")
    if health.uncertainty_reason:
        lines.append(f"Warning: {health.uncertainty_reason}")
    lines.extend(f"Warning: {warning}" for warning in summarize_power(battery).warnings)
    lines.extend(
        [
            f"Reported gauge : {fmt(battery.remaining_percentage, suffix='%')}",
            f"Remaining      : {fmt_capacity(battery.remaining_capacity_wh, battery.design_voltage_v)}",
            f"Full charge    : {fmt_capacity(battery.full_charge_capacity_wh, battery.design_voltage_v)}",
            f"Design         : {fmt_capacity(battery.design_capacity_wh, battery.design_voltage_v)}",
            f"Energy fill    : {fmt(health.implied_charge_pct, 1, '%')}",
            f"Capacity health: {fmt(health.capacity_health_pct, 2, '%')} [{class_label}]",
            f"Lenovo health  : {fmt(health.lenovo_health)}",
            f"Cycles         : {fmt(battery.cycle_count)}",
            f"Voltage        : {fmt(battery.voltage, 2, ' V')}",
            f"Temperature    : {fmt(battery.temperature_c, 1, ' °C')}",
            f"Power          : {fmt(battery.wattage, 2, ' W')}",
            f"Status         : {fmt(battery.status)}",
            "",
            f"Manufacturer   : {fmt(battery.manufacturer)}",
            f"Chemistry      : {fmt(battery.device_chemistry)}",
            f"FRU            : {fmt(battery.fru_part_number)}",
            f"Barcode        : {fmt(battery.barcode)}",
            f"Serial         : {show_id(battery.serial_number, show_ids)}",
            f"Firmware       : {fmt(battery.firmware_version)}",
            f"Adapter        : {fmt(battery.adapter)}",
            "",
            f"Learn more     : {SETTINGS.lenovo_battery_help_url}",
        ]
    )
    return "\n".join(lines)


def show_message_box(title: str, text: str) -> None:
    """Windows MessageBox when available; Tk dialog otherwise."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
            return
        except Exception:
            pass
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(title, text)
        root.destroy()
    except Exception:
        print(text)
