"""Copyable details from the current reading; opening does not query hardware."""
import tkinter as tk
from tkinter import ttk

from psum.battery.health import calculate_health
from psum.battery.telemetry import BatteryTelemetry
from psum.battery.charging_state import charging_state
from psum.battery.cell_voltage import cell_group_voltage_label


def detail_rows(t: BatteryTelemetry) -> list[tuple[str, str, str]]:
    health = calculate_health(t)
    def show(value, suffix=""):
        return "Unavailable" if value is None else f"{value}{suffix}"
    def energy(value):
        return "Unavailable" if value is None else f"{value:g} mWh ({value / 1000:.2f} Wh)"
    return [
        ("Battery name", show(t.name), "Windows WMI Win32_Battery"),
        ("Device name / reported part code", show(t.device_name), "Windows WMI BatteryStaticData; not a verified FRU"),
        ("Manufacturer", show(t.manufacturer), "Windows WMI BatteryStaticData"),
        ("Chemistry", show(t.chemistry), "Windows WMI BatteryStaticData"),
        ("Firmware", show(t.firmware_version), "Not exposed by current Windows collector"),
        ("Reported charge", show(t.charge_percent, "%"), "Windows API; aggregate system gauge"),
        ("Power state", charging_state(t).value, "Windows API + WMI"),
        ("Remaining energy", energy(t.remaining_capacity_mwh), "Windows WMI BatteryStatus"),
        ("Full charge capacity", energy(t.full_charge_capacity_mwh), t.full_charge_capacity_source or "Unavailable"),
        ("Design capacity", energy(t.design_capacity_mwh), t.design_capacity_source or "Unavailable"),
        ("Capacity health", show(health.percent, "%") if health.percent is not None else health.label,
         health.uncertainty_reason or "Derived: full / design capacity"),
        ("Capacity wear", show(health.wear_percent, "%"), "Derived: 100 - capacity health"),
        ("Warning energy level", energy(t.default_alert2_mwh), "Manufacturer DefaultAlert2; not a Windows notification setting"),
        ("Low energy level", energy(t.default_alert1_mwh), "Manufacturer DefaultAlert1; not a Windows notification setting"),
        ("Capacity units", "Relative; energy values withheld" if t.relative_capacity_units else "mWh when reported", "Windows WMI BatteryStaticData capabilities"),
        ("Cycle count", show(t.cycle_count), t.cycle_count_source or "Unavailable"),
        ("Voltage", show(t.voltage_mv / 1000 if t.voltage_mv is not None else None, " V"), t.voltage_warning or "Windows WMI BatteryStatus"),
        ("Design voltage", show(t.design_voltage_mv / 1000 if t.design_voltage_mv is not None else None, " V"), t.design_voltage_source or "Unavailable from Windows WMI BatteryStaticData"),
        ("Lenovo design reference", show(t.lenovo_design_reference_mv / 1000 if t.lenovo_design_reference_mv is not None else None, " V"), t.lenovo_design_reference_source or t.lenovo_design_reference_issue or "Unavailable"),
        ("Average series-group voltage", cell_group_voltage_label(t), "Estimated: pack / inferred series count; individual voltages and imbalance unknown"),
        ("Temperature", show(t.temperature_c, " °C"), "Windows WMI BatteryTemperature"),
        ("Battery matching", t.per_battery_issue or "No conflicting WMI rows detected", "Windows WMI; not physical identity verification"),
    ]


class BatteryInfo(tk.Toplevel):
    def __init__(self, master, telemetry: BatteryTelemetry, reading_time: str | None):
        super().__init__(master)
        self.title("Battery Info")
        self.geometry("900x580")
        self.minsize(620, 360)
        self.transient(master)
        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)
        ttk.Label(self, text=f"Reading captured at {reading_time or 'unknown'} · reopen for a newer reading",
                  wraplength=850).grid(row=0, column=0, sticky="w", padx=12, pady=12)
        self.rows = detail_rows(telemetry)
        self.table = ttk.Treeview(self, columns=("field", "value", "source"), show="headings")
        for name, width in (("field", 190), ("value", 250), ("source", 430)):
            self.table.heading(name, text=name.title())
            self.table.column(name, width=width, stretch=False)
        self.table.grid(row=1, column=0, sticky="nsew", padx=(12, 0))
        for row in self.rows:
            self.table.insert("", "end", values=row)
        vertical = ttk.Scrollbar(self, orient="vertical", command=self.table.yview)
        vertical.grid(row=1, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.table.xview)
        horizontal.grid(row=2, column=0, sticky="ew", padx=12)
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        buttons = ttk.Frame(self, padding=12)
        buttons.grid(row=3, column=0, sticky="ew")
        ttk.Button(buttons, text="Copy selected", command=self.copy_selected).pack(side="left")
        ttk.Button(buttons, text="Copy all", command=self.copy_all).pack(side="left", padx=8)
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        self.table.bind("<Control-c>", lambda _event: self.copy_selected())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.reading_time = reading_time

    def _copy(self, rows):
        self.clipboard_clear()
        self.clipboard_append("\n".join("\t".join(map(str, row)) for row in rows))

    def copy_selected(self):
        self._copy([self.table.item(item, "values") for item in self.table.selection()])

    def copy_all(self):
        self._copy([("Reading time", self.reading_time or "Unknown", "PSUM acquisition time"), *self.rows])
