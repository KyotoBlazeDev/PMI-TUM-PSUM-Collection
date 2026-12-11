"""PSUM-PMI — Power Management Info, a member of the PSUM family."""
from pathlib import Path
import csv
import ctypes
from ctypes import wintypes
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter import font as tkfont

# Lenovo Cake& foundations, read 7 October 2026: https://cake.lenovo.com/foundations
# Opaque color roles only; ttk does not render Cake's translucent surfaces.
CAKE_COLORS = {
    "Light": dict(canvas="#f9f9f9", container="#ffffff", text="#25262d",
                  secondary="#44464e", primary="#394edb", hover="#2034b7",
                  pressed="#132384", on_primary="#f0efff", border="#e3e3e3",
                  surface="#f0f0f0", success="#38871d", warning="#f36420", error="#df2e3c"),
    "Dark": dict(canvas="#121318", container="#25262d", text="#ffffff",
                 secondary="#c6c6cf", primary="#bcc3ff", hover="#98a4ff",
                 pressed="#7586ff", on_primary="#132384", border="#5e5e5e",
                 surface="#322f30", success="#84db65", warning="#ff8c5d", error="#feb4b1"),
}

ROOT = Path(__file__).resolve().parent / "PSUM-PMI"
SETTINGS = ROOT / "Settings" / "settings.json"
HISTORY = ROOT / "data" / "timeline.json"
CHEMISTRY = {1: "Other", 2: "Unknown", 3: "Lead acid", 4: "Nickel cadmium",
             5: "Nickel metal hydride", 6: "Lithium ion", 7: "Zinc air", 8: "Lithium polymer"}


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    temporary.replace(path)


def decode_status(ac, flags, percent, seconds, saver=0):
    present = None if flags == 255 else not bool(flags & 128)
    level = percent if 0 <= percent <= 100 and present is not False else None
    source = {0: "DC · Battery", 1: "AC · Plugged in"}.get(ac, "Unknown")
    if present is False:
        state = "No battery"
    elif flags == 255:
        state = "Unknown"
    elif flags & 8:
        state = "Charging"
    elif flags & 4:
        state = "Critical"
    elif flags & 2:
        state = "Low"
    elif ac == 1:
        state = "AC power"
    elif ac == 0:
        state = "Discharging"
    else:
        state = "Unknown"
    # AC connection does not imply charging (for example, charge thresholds).
    if present is False:
        charging = "No battery installed"
    elif flags == 255:
        charging = "Unavailable"
    elif flags & 8:
        charging = "Charging"
    elif ac == 0:
        charging = "Discharging"
    elif ac == 1:
        charging = "Plugged in, not charging"
    else:
        charging = "Unavailable"
    return dict(source=source, state=state, charging=charging, percent=level,
                seconds=None if seconds == 0xFFFFFFFF or present is False else seconds,
                saver=bool(saver), present=present)


def power_status():
    if os.name != "nt":
        raise OSError("Live monitoring requires Windows.")
    class Status(ctypes.Structure):
        _fields_ = [("ac", wintypes.BYTE), ("flags", wintypes.BYTE),
                    ("percent", wintypes.BYTE), ("saver", wintypes.BYTE),
                    ("seconds", wintypes.DWORD), ("full", wintypes.DWORD)]
    status = Status()
    api = ctypes.WinDLL("kernel32", use_last_error=True).GetSystemPowerStatus
    api.argtypes = [ctypes.POINTER(Status)]
    api.restype = wintypes.BOOL
    if not api(ctypes.byref(status)):
        raise ctypes.WinError(ctypes.get_last_error())
    return decode_status(status.ac, status.flags, status.percent, status.seconds, status.saver)


def battery_list():
    if os.name != "nt":
        raise OSError("Battery inventory requires Windows.")
    command = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$warnings = [System.Collections.Generic.List[string]]::new()
function Read-BatteryClass($namespace, $class, $fields) {
    try { @(Get-CimInstance -Namespace $namespace -ClassName $class |
        Select-Object -Property $fields) }
    catch { $warnings.Add("${class}: $($_.Exception.Message)") }
}
$data = @{
    Basic = @(Read-BatteryClass root/cimv2 Win32_Battery @('Name','DeviceID','Chemistry','EstimatedChargeRemaining','DesignCapacity','FullChargeCapacity','DesignVoltage','Status'))
    Static = @(Read-BatteryClass root/wmi BatteryStaticData @('InstanceName','DesignedCapacity','Capabilities','Chemistry'))
    Full = @(Read-BatteryClass root/wmi BatteryFullChargedCapacity @('InstanceName','FullChargedCapacity'))
    Live = @(Read-BatteryClass root/wmi BatteryStatus @('InstanceName','RemainingCapacity','Voltage','ChargeRate','DischargeRate','Charging','Discharging','PowerOnline'))
    Cycles = @(Read-BatteryClass root/wmi BatteryCycleCount @('InstanceName','CycleCount'))
}
if ($warnings.Count -eq 5) { throw ($warnings -join '; ') }
$data.Lenovo = @(Read-BatteryClass root/Lenovo Lenovo_Battery @('DeviceChemistry','FirmwareVersion','DesignVoltage','Voltage'))
$data.Warnings = @($warnings.ToArray())
ConvertTo-Json -InputObject $data -Depth 5 -Compress
"""
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                            capture_output=True, encoding="utf-8-sig", errors="replace", timeout=20,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise OSError(result.stderr.strip() or "Windows battery inventory is unavailable.")
    return merge_battery_data(json.loads(result.stdout))


def measurement(value, positive=False):
    """Reject Windows unknown sentinels; retain real zero readings."""
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < 0 or value >= 0xFFFFFFFF
            or (positive and value == 0)):
        return None
    return value


def chemistry_text(value, cim=False):
    """CIM enum and WMI four-character chemistry codes are different formats."""
    if value is None or isinstance(value, bool):
        return 'Not reported'
    if cim:
        return CHEMISTRY.get(value, 'Other / unreported')
    if isinstance(value, list) and all(isinstance(n, int) and 0 <= n <= 255 for n in value):
        value = bytes(value).decode('ascii', errors='replace')
    elif isinstance(value, int) and 0 <= value <= 0xFFFFFFFF:
        value = value.to_bytes(4, 'little').decode('ascii', errors='replace')
    raw = str(value).strip().rstrip('\x00').strip()
    codes = {'LION': 'Lithium ion', 'LI-ION': 'Lithium ion', 'LIP': 'Lithium polymer',
             'PBAC': 'Lead acid', 'NICD': 'Nickel cadmium', 'NIMH': 'Nickel metal hydride',
             'NIZN': 'Nickel zinc', 'RAM': 'Rechargeable alkaline-manganese'}
    return codes.get(raw.upper(), raw or 'Not reported')


def voltage_text(value, windows=False):
    if windows:
        number = measurement(value, True)
        return f'{number / 1000:.3f} V' if number is not None else 'Not reported'
    # Lenovo returns localized text with explicit units. Preserve the unit and
    # decimal precision; do not infer units for bare numbers.
    raw = str(value or '').strip()
    if raw.lower().endswith('v'):
        magnitude = raw[:-1].strip().replace(',', '.')
        try:
            number = float(magnitude)
            if math.isfinite(number) and number > 0:
                return f'{magnitude} V'
        except ValueError:
            pass
    return f'{raw} (as reported)' if raw else 'Not reported'


def merge_battery_data(data):
    """Join ROOT/WMI classes by unique InstanceName, never by list order."""
    def rows(key):
        value = data.get(key, [])
        return value if isinstance(value, list) else [value] if isinstance(value, dict) else []

    def match(key, instance):
        matches = [r for r in rows(key) if instance and
                   str(r.get('InstanceName', '')).casefold() == instance.casefold()]
        return matches[0] if len(matches) == 1 else {}

    basic, static = rows('Basic'), rows('Static')
    anchors = static or rows('Live') or rows('Full') or rows('Cycles')
    # An available WMI class anchors identity even if static data is missing.
    packs = []
    for anchor in anchors:
        s = match('Static', anchor.get('InstanceName'))
        instance = anchor.get('InstanceName')
        if not instance or sum(str(r.get('InstanceName', '')).casefold() == instance.casefold()
                               for r in anchors) != 1:
            continue
        b = dict(basic[0]) if len(anchors) == len(basic) == 1 else {}
        b.update(Name=b.get('Name') or instance, DeviceID=instance,
                 Source='Windows WMI', ProviderWarnings=data.get('Warnings', []))
        b['WindowsChemistry'] = chemistry_text(s.get('Chemistry'))
        if b['WindowsChemistry'] == 'Not reported':
            b['WindowsChemistry'] = chemistry_text(b.get('Chemistry'), cim=True)
        capabilities = measurement(s.get('Capabilities'))
        relative = bool(int(capabilities) & 0x40000000) if capabilities is not None else None
        full, live, cycles = (match(key, instance) for key in ('Full', 'Live', 'Cycles'))
        b['DesignCapacity'] = measurement(s.get('DesignedCapacity'), True)
        b['FullChargeCapacity'] = measurement(full.get('FullChargedCapacity'), True)
        b['CycleCount'] = measurement(cycles.get('CycleCount'))
        b['VoltageV'] = voltage / 1000 if (voltage := measurement(live.get('Voltage'), True)) is not None else None
        b['PackState'] = ('Charging' if live.get('Charging') is True and live.get('Discharging') is False
                          else 'Discharging' if live.get('Discharging') is True and live.get('Charging') is False
                          else 'Idle' if live.get('Charging') is False and live.get('Discharging') is False
                          else 'Unavailable')
        field = {'Charging': 'ChargeRate', 'Discharging': 'DischargeRate'}.get(b['PackState'])
        rate = measurement(live.get(field)) if field else None
        if rate == 0x80000000:
            rate = None
        b['PowerW'] = rate / 1000 if rate is not None and relative is False else None
        remaining = measurement(live.get('RemainingCapacity'))
        b['EstimatedChargeRemaining'] = (round(remaining / b['FullChargeCapacity'] * 100)
            if remaining is not None and b['FullChargeCapacity'] and remaining <= b['FullChargeCapacity']
            else b.get('EstimatedChargeRemaining'))
        if relative is not False:
            b['DesignCapacity'] = b['FullChargeCapacity'] = None
        b['RelativeUnits'] = relative
        packs.append(b)
    result = packs or [dict(b, WindowsChemistry=chemistry_text(b.get('Chemistry'), cim=True),
                           Source='Windows basic inventory', ProviderWarnings=data.get('Warnings', [])) for b in basic]
    # Lenovo's locally observed schema has no serial or timestamp. Keep machine
    # snapshots separate rather than asserting they belong to the selected pack.
    snapshots = [{'Chemistry': chemistry_text(r.get('DeviceChemistry')),
                  'Firmware': str(r.get('FirmwareVersion') or '').strip() or 'Not reported',
                  'DesignVoltage': voltage_text(r.get('DesignVoltage')),
                  'Voltage': voltage_text(r.get('Voltage'))}
                 for r in rows('Lenovo')[:4]]
    for b in result:
        b['LenovoSnapshots'] = snapshots
    return result


def capacity(value, unit="mWh"):
    return f"{value:,} {unit}" if isinstance(value, (float, int)) and value > 0 else "Not reported"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PSUM-PMI · Power Management Info")
        self.geometry("1080x780")
        self.minsize(960, 740)
        saved = read_json(SETTINGS, {})
        self.settings = saved if isinstance(saved, dict) else {}
        self.style = ttk.Style(self)
        self.ui_font = "Rookery New" if "Rookery New" in tkfont.families(self) else "Segoe UI"
        self.theme_choices = ("Dark", "Light", *sorted(self.style.theme_names()))
        for name in ("psum_dark", "psum_light"):
            self.style.theme_create(name, parent="clam")
        self.theme = tk.StringVar(value=self.settings.get("theme", "Dark"))
        if self.theme.get() not in self.theme_choices:
            self.theme.set("Dark")
        interval = self.settings.get("interval", 5)
        self.interval = tk.IntVar(value=interval if interval in (2, 5, 10, 30, 60) else 5)
        self.record = tk.BooleanVar(value=bool(self.settings.get("record", True)))
        history = read_json(HISTORY, [])
        self.history = [r for r in history if isinstance(r, dict) and
                        all(k in r for k in ("time", "source", "state", "percent"))][-2000:] if isinstance(history, list) else []
        self.events = queue.Queue()
        self.syncing = False
        self.inventory_updated = None
        self.inventory_error = None
        self.inventory_timer = None
        self.poll_timer = None
        self.batteries = []
        self.current = None
        self.started = time.time()
        self.last_record = 0
        self.build()
        self.apply_theme()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind('<F5>', lambda event: self.refresh())
        self.poll_timer = self.after(100, self.poll)
        self.inventory_timer = self.after(100, self.sync)
        self.consume_timer = self.after(100, self.consume)
        self.freshness_timer = self.after(1000, self.update_freshness)

    def build(self):
        header = ttk.Frame(self, padding=(32, 20))
        header.pack(fill="x")
        ttk.Label(header, text="PSUM / PMI", style="Brand.TLabel").pack(side="left")
        ttk.Label(header, text="Power Management Info", style="Muted.TLabel").pack(side="left", padx=24)
        self.sync_button = ttk.Button(header, text="Refresh / F5", command=self.refresh, style="Primary.TButton")
        self.sync_button.pack(side="right")
        self.book = ttk.Notebook(self)
        self.book.enable_traversal()
        self.book.pack(fill="both", expand=True, padx=32, pady=(0, 12))
        self.tabs = {}
        for name in ("Power", "Stats", "Exp", "Info", "List", "Timeline", "Calibrate", "Settings"):
            frame = ttk.Frame(self.book, padding=24)
            self.book.add(frame, text={"Stats": "Statistics", "Exp": "Session", "Info": "Details", "List": "Batteries", "Calibrate": "Calibration"}.get(name, name))
            self.tabs[name] = frame
        power = self.tabs["Power"]
        ttk.Label(power, text="Your power, at a glance", style="Title.TLabel").pack(anchor="w")
        ttk.Label(power, text="System power · All installed batteries", style="Muted.TLabel").pack(anchor="w", pady=(4, 10))
        hero = ttk.Frame(power)
        hero.pack(fill="x")
        self.battery_gauge = tk.Canvas(hero, width=270, height=80, highlightthickness=0)
        self.battery_gauge.pack(side="left", padx=(0, 24))
        self.battery_gauge.bind('<Configure>', lambda event: self.draw_battery())
        self.level = ttk.Label(hero, text="—", style="Level.TLabel")
        self.level.pack(side="left")
        self.bar = ttk.Progressbar(power, maximum=100)
        self.bar.pack(fill="x", pady=(6, 12))
        system_cards = ttk.Frame(power)
        system_cards.pack(fill="x")
        self.power_values = {}
        for i, label in enumerate(("Power state", "Power source", "Charging state", "Estimated remaining", "Battery saver", "Last updated")):
            row = ttk.Frame(system_cards, padding=(16, 4), style="Card.TFrame")
            row.grid(row=i // 3, column=i % 3, sticky="nsew", padx=4, pady=4)
            system_cards.columnconfigure(i % 3, weight=1, uniform='system')
            ttk.Label(row, text=label, style="CardMuted.TLabel").pack(anchor="w")
            value = ttk.Label(row, text="Waiting…", style="CardValue.TLabel", wraplength=240)
            value.pack(anchor="w")
            self.power_values[label] = value
        pack_header = ttk.Frame(power)
        pack_header.pack(fill="x", pady=(8, 5))
        ttk.Label(pack_header, text="Selected battery", style="Value.TLabel").pack(side="left")
        self.dashboard_selector = ttk.Combobox(pack_header, state="readonly", width=32)
        self.dashboard_selector.pack(side="right")
        self.dashboard_selector.bind('<<ComboboxSelected>>', self.select_dashboard_pack)
        self.dashboard_freshness = ttk.Label(power, text="Waiting for battery details…", style="Muted.TLabel")
        self.dashboard_freshness.pack(anchor="w")
        pack_cards = ttk.Frame(power)
        pack_cards.pack(fill="x", pady=(5, 0))
        self.pack_values = {}
        for i, label in enumerate(('Pack charge', 'Pack state', 'Capacity health', 'Cycle count', 'Current voltage', 'Charge/discharge power')):
            card = ttk.Frame(pack_cards, padding=(16, 4), style="Card.TFrame")
            card.grid(row=i // 3, column=i % 3, sticky="nsew", padx=4, pady=4)
            pack_cards.columnconfigure(i % 3, weight=1, uniform='pack')
            ttk.Label(card, text=label, style="CardMuted.TLabel").pack(anchor="w")
            value = ttk.Label(card, text="Unavailable", style="CardValue.TLabel", wraplength=240)
            value.pack(anchor="w")
            self.pack_values[label] = value
        self.stats = self.text_panel("Stats", "Battery statistics")
        self.exp = self.text_panel("Exp", "Your power journey")
        info = self.tabs["Info"]
        ttk.Label(info, text="Battery information", style="Title.TLabel").pack(anchor="w")
        self.freshness = ttk.Label(info, text="Waiting for battery details…", style="Muted.TLabel")
        self.freshness.pack(anchor="w", pady=(8, 0))
        self.selector = ttk.Combobox(info, state="readonly")
        self.selector.pack(fill="x", pady=15)
        self.selector.bind("<<ComboboxSelected>>", lambda e: self.render_info())
        info_body = ttk.Frame(info)
        info_body.pack(fill="both", expand=True)
        self.info = tk.Text(info_body, wrap="word", relief="flat", font=(self.ui_font, -14), padx=14, pady=14)
        info_scroll = ttk.Scrollbar(info_body, command=self.info.yview)
        self.info.configure(yscrollcommand=info_scroll.set)
        self.info.pack(side="left", fill="both", expand=True)
        info_scroll.pack(side="right", fill="y")
        self.inventory = self.table("List", ("Battery", "Device ID", "Chemistry", "Charge", "Status"))
        ttk.Label(self.tabs["List"], text="Displays up to four installed batteries. PMISync refreshes the inventory.", style="Muted.TLabel").pack(anchor="w", pady=12)
        timeline = self.tabs["Timeline"]
        ttk.Button(timeline, text="Export CSV…", command=self.export).pack(anchor="e", pady=(0, 12))
        self.timeline = self.table("Timeline", ("Time", "Source", "State", "Charge"))
        self.chart = tk.Canvas(timeline, height=150, highlightthickness=0)
        self.chart.pack(fill="x", pady=(15, 0))
        self.chart.bind("<Configure>", lambda e: self.draw_chart())
        calibration = self.text_panel("Calibrate", "Calibration guidance")
        self.set_text(calibration, "PSUM-PMI observes the battery; calibration is performed through your device manufacturer's procedure.\n\n"
                      "1. Open the manufacturer's support instructions for your exact laptop or battery model.\n\n"
                      "2. If available, use its battery gauge reset or calibration utility and follow its instructions.\n\n"
                      "3. Keep PSUM-PMI open to observe charge and power state, and review the Timeline afterward.\n\n"
                      "Calibration adjusts a charge estimate; it does not restore lost capacity. PSUM-PMI does not force a discharge or change charging controls.")
        settings = self.tabs["Settings"]
        ttk.Label(settings, text="Make PMI yours", style="Title.TLabel").pack(anchor="w", pady=(0, 20))
        ttk.Label(settings, text="Theme").pack(anchor="w")
        self.theme_picker = ttk.Combobox(settings, textvariable=self.theme, values=self.theme_choices, state="readonly", width=22)
        self.theme_picker.pack(anchor="w", pady=(6, 18))
        self.theme_picker.bind("<<ComboboxSelected>>", lambda e: self.apply_theme())
        ttk.Label(settings, text="Refresh interval (seconds)").pack(anchor="w")
        ttk.Combobox(settings, textvariable=self.interval, values=(2, 5, 10, 30, 60), state="readonly", width=22).pack(anchor="w", pady=(6, 18))
        ttk.Checkbutton(settings, text="Save a local timeline (one sample per minute, up to 2,000)", variable=self.record).pack(anchor="w", pady=8)
        ttk.Button(settings, text="Save settings", command=self.save_settings, style="Primary.TButton").pack(anchor="w", pady=16)
        ttk.Label(settings, text=f"Screen resolution: {self.winfo_screenwidth()} × {self.winfo_screenheight()} px", style="Muted.TLabel").pack(anchor="w")
        ttk.Label(settings, text=f"Python {sys.version.split()[0]} · Tcl {self.tk.call('info', 'patchlevel')} · Tk {self.tk.call('package', 'provide', 'Tk')}", style="Muted.TLabel").pack(anchor="w", pady=(8, 0))
        ttk.Label(settings, text="PSUM-PMI · A member of the PSUM family\nBased on Power Management Info by Felisitas Faya Paramesthi\nEnglish · Free · Preview 1.0\nData stays on this computer. No network sync or telemetry.", style="Muted.TLabel", justify="left").pack(anchor="w", pady=24)
        self.footer = ttk.Label(self, text="Connecting to Windows…", style="Muted.TLabel", padding=(28, 8))
        self.footer.pack(fill="x")
        self.render_history()

    def text_panel(self, tab, title):
        frame = self.tabs[tab]
        ttk.Label(frame, text=title, style="Title.TLabel").pack(anchor="w", pady=(0, 16))
        text = tk.Text(frame, wrap="word", relief="flat", font=(self.ui_font, -14), padx=16, pady=16)
        text.pack(fill="both", expand=True)
        return text

    def table(self, tab, columns):
        container = ttk.Frame(self.tabs[tab])
        container.pack(fill="both", expand=True)
        tree = ttk.Treeview(container, columns=columns, show="headings", height=9)
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=150, minwidth=70)
        scroll = ttk.Scrollbar(container, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return tree

    @staticmethod
    def set_text(widget, content):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")

    def apply_theme(self):
        s = self.style
        selected = self.theme.get()
        if selected not in ("Dark", "Light"):
            s.theme_use(selected)
            self.bg = s.lookup("TFrame", "background") or "#f0f0f0"
            self.panel = s.lookup("Treeview", "fieldbackground") or "#ffffff"
            self.fg = s.lookup("TLabel", "foreground") or "#000000"
            self.muted = self.fg
            self.warning, self.error = "#a34600", "#c42736"
            self.accent = s.lookup("TLabel", "foreground") or self.fg
            self.selection_bg = s.lookup("Treeview", "background", ("selected",)) or "#0078d7"
            self.selection_fg = s.lookup("Treeview", "foreground", ("selected",)) or "#ffffff"
            self.configure(bg=self.bg)
            for name, font in (("Brand.TLabel", ("Segoe UI", 22, "bold")),
                               ("Title.TLabel", ("Segoe UI", 22, "bold")),
                               ("Level.TLabel", ("Segoe UI", 40, "bold")),
                               ("Value.TLabel", ("Segoe UI", 13, "bold"))):
                s.configure(name, font=font)
            s.configure("Treeview", rowheight=32)
            self.paint_plain_widgets()
            return
        s.theme_use("psum_dark" if selected == "Dark" else "psum_light")
        colors = CAKE_COLORS[selected]
        self.bg, self.panel = colors["canvas"], colors["container"]
        self.fg, self.muted, self.accent = colors["text"], colors["secondary"], colors["primary"]
        self.selection_bg, self.selection_fg = self.accent, colors["on_primary"]
        self.warning, self.error = colors["warning"], colors["error"]
        self.configure(bg=self.bg)
        s.configure(".", background=self.bg, foreground=self.fg, font=(self.ui_font, -14))
        s.configure("TFrame", background=self.bg)
        s.configure("TLabel", background=self.bg, foreground=self.fg)
        s.configure("Muted.TLabel", foreground=self.muted)
        s.configure("Brand.TLabel", font=(self.ui_font, -28, "bold"))
        s.configure("Title.TLabel", font=(self.ui_font, -28, "bold"))
        s.configure("Level.TLabel", font=(self.ui_font, -42, "bold"), foreground=self.accent)
        s.configure("Value.TLabel", font=(self.ui_font, -16, "bold"))
        s.configure("Card.TFrame", background=self.panel, relief="solid", borderwidth=1, bordercolor=colors["border"])
        s.configure("CardMuted.TLabel", background=self.panel, foreground=self.muted)
        s.configure("CardValue.TLabel", background=self.panel, foreground=self.fg, font=(self.ui_font, -16, "bold"))
        s.configure("TButton", background=self.panel, foreground=self.fg, padding=(16, 10),
                    bordercolor=colors["border"], focusthickness=2, focuscolor=self.accent)
        s.map("TButton", background=[("disabled", self.panel), ("pressed", colors["pressed"]), ("active", colors["hover"])],
              foreground=[("disabled", self.muted), ("pressed", colors["on_primary"]), ("active", colors["on_primary"])])
        s.configure("Primary.TButton", background=self.accent, foreground=colors["on_primary"])
        s.map("Primary.TButton", background=[("disabled", colors["surface"]), ("pressed", colors["pressed"]), ("active", colors["hover"])],
              foreground=[("disabled", self.muted), ("!disabled", colors["on_primary"])])
        s.configure("TCheckbutton", background=self.bg, foreground=self.fg)
        s.map("TCheckbutton", background=[("active", self.bg)],
              foreground=[("disabled", self.muted), ("active", self.fg)])
        s.configure("TNotebook", background=self.bg, borderwidth=0)
        s.configure("TNotebook.Tab", background=self.panel, padding=(12, 10))
        s.map("TNotebook.Tab", background=[("selected", self.selection_bg)], foreground=[("selected", self.selection_fg)])
        s.configure("Treeview", background=self.panel, fieldbackground=self.panel, foreground=self.fg, rowheight=32)
        s.configure("Treeview.Heading", background=self.bg, foreground=self.muted, padding=8)
        s.map("Treeview", background=[("selected", self.selection_bg)], foreground=[("selected", self.selection_fg)])
        s.configure("TCombobox", fieldbackground=self.panel, foreground=self.fg,
                    background=self.panel, arrowcolor=self.fg, bordercolor=self.muted,
                    selectbackground=self.selection_bg, selectforeground=self.selection_fg)
        s.map("TCombobox", fieldbackground=[("readonly", self.panel)],
              foreground=[("disabled", self.muted), ("readonly", self.fg)],
              background=[("active", self.panel), ("readonly", self.panel)],
              arrowcolor=[("disabled", self.muted), ("active", self.fg)])
        s.configure("Vertical.TScrollbar", background=self.panel, troughcolor=self.bg,
                    arrowcolor=self.fg, bordercolor=self.bg)
        s.map("Vertical.TScrollbar", background=[("active", self.selection_bg)])
        s.configure("Horizontal.TProgressbar", background=self.accent, troughcolor=self.panel)
        self.paint_plain_widgets()

    def paint_plain_widgets(self):
        # Combobox popup listboxes are classic Tk widgets, outside the ttk theme.
        self.option_add("*TCombobox*Listbox.background", self.panel)
        self.option_add("*TCombobox*Listbox.foreground", self.fg)
        self.option_add("*TCombobox*Listbox.selectBackground", self.selection_bg)
        self.option_add("*TCombobox*Listbox.selectForeground", self.selection_fg)

        def paint(parent):
            for child in parent.winfo_children():
                if isinstance(child, tk.Text):
                    child.configure(bg=self.panel, fg=self.fg, insertbackground=self.fg,
                                    selectbackground=self.selection_bg, selectforeground=self.selection_fg,
                                    inactiveselectbackground=self.selection_bg)
                if isinstance(child, ttk.Combobox):
                    # Restyle already-created popups as well as future ones.
                    popup = self.tk.call("ttk::combobox::PopdownWindow", str(child))
                    self.tk.call(str(popup) + ".f.l", "configure",
                                 "-background", self.panel, "-foreground", self.fg,
                                 "-selectbackground", self.selection_bg,
                                 "-selectforeground", self.selection_fg)
                paint(child)
        paint(self)
        self.chart.configure(bg=self.panel)
        self.draw_chart()
        self.draw_battery()

    def draw_battery(self):
        if not hasattr(self, 'panel'):
            return
        canvas = self.battery_gauge
        canvas.configure(bg=self.bg)
        canvas.delete('all')
        percent = self.current.get('percent') if self.current else None
        color = (self.error if percent is not None and percent <= 5 else
                 self.warning if percent is not None and percent <= 20 else self.accent)
        canvas.create_rectangle(8, 12, 246, 87, outline=self.muted, width=3, fill=self.panel)
        canvas.create_rectangle(248, 34, 261, 65, fill=self.muted, outline='')
        if percent is not None and percent > 0:
            canvas.create_rectangle(14, 18, 14 + 226 * percent / 100, 81, fill=color, outline='')
        if percent is None:
            canvas.create_text(127, 50, text='No charge reading', fill=self.fg, font=('Segoe UI', 12))
        canvas.scale('all', 0, 0, 1, max(canvas.winfo_height(), 80) / 100)

    def select_dashboard_pack(self, event=None):
        index = self.dashboard_selector.current()
        if index >= 0:
            self.selector.current(index)
            self.render_info()

    def render_dashboard_pack(self):
        index = self.selector.current()
        b = self.batteries[index] if 0 <= index < len(self.batteries) else {}
        self.dashboard_selector['values'] = self.selector['values']
        if b:
            self.dashboard_selector.current(index)
        else:
            self.dashboard_selector.set('No battery details available')
        design, full = measurement(b.get('DesignCapacity'), True), measurement(b.get('FullChargeCapacity'), True)
        percent = b.get('EstimatedChargeRemaining')
        voltage, watts, cycles = b.get('VoltageV'), b.get('PowerW'), b.get('CycleCount')
        values = {'Pack charge': f'{percent}%' if measurement(percent) is not None and percent <= 100 else 'Unavailable',
                  'Pack state': b.get('PackState', 'Unavailable'),
                  'Capacity health': f'{full / design * 100:.1f}%' if design and full else 'Not reported',
                  'Cycle count': str(cycles) if cycles is not None else 'Not reported',
                  'Current voltage': f'{voltage:.2f} V' if voltage is not None else 'Not reported',
                  'Charge/discharge power': f'{watts:.2f} W' if watts is not None else 'Not reported'}
        for label, value in values.items():
            self.pack_values[label].configure(text=value)

    def poll(self):
        if self.poll_timer is not None:
            self.after_cancel(self.poll_timer)
            self.poll_timer = None
        try:
            self.current = power_status()
            p = self.current
            self.level.configure(text=f"{p['percent']}%" if p['percent'] is not None else "Unavailable")
            self.bar['value'] = p['percent'] or 0
            seconds = p['seconds']
            remaining = f"{seconds // 3600}h {(seconds % 3600) // 60}m" if seconds is not None else "Not reported"
            for key, value in {"Power state": p['state'], "Power source": p['source'],
                               "Charging state": p['charging'],
                               "Estimated remaining": remaining, "Battery saver": "On" if p['saver'] else "Off",
                               "Last updated": time.strftime("%H:%M:%S")}.items():
                self.power_values[key].configure(text=value)
            self.footer.configure(text="Live · Windows system power · PSUM-PMI")
            if p['present'] is False:
                self.footer.configure(text="No battery installed · Power source is reported separately")
            elif p['percent'] is None or p['present'] is None:
                self.footer.configure(text="Battery information is partially unavailable from Windows")
            if self.record.get() and time.time() - self.last_record >= 60:
                self.history.append(dict(time=time.strftime("%Y-%m-%d %H:%M:%S"), **p))
                self.history = self.history[-2000:]
                self.last_record = time.time()
                try:
                    write_json(HISTORY, self.history)
                except OSError as exc:
                    self.footer.configure(text=f"Live · Timeline could not be saved: {exc}")
                self.render_history()
        except OSError as exc:
            self.current = None
            self.level.configure(text="Unavailable")
            self.bar['value'] = 0
            for value in self.power_values.values():
                value.configure(text="Unavailable")
            self.footer.configure(text=f"Monitoring unavailable: {exc}")
        self.render_stats()
        self.draw_battery()
        self.poll_timer = self.after(self.interval.get() * 1000, self.poll)

    def refresh(self):
        self.poll()
        self.sync()

    def update_freshness(self):
        age = int(time.monotonic() - self.inventory_updated) if self.inventory_updated is not None else None
        text = 'Battery details unavailable' if age is None else f'Battery details collected {age}s ago'
        if self.inventory_error:
            text += ' · Refresh failed; previous readings are stale'
        elif age is not None and age >= 60:
            text += ' · Stale'
        if self.syncing:
            text += ' · Refreshing…'
        self.freshness.configure(text=text)
        self.dashboard_freshness.configure(text=text)
        self.freshness_timer = self.after(1000, self.update_freshness)

    def sync(self):
        if self.syncing:
            return
        if self.inventory_timer is not None:
            self.after_cancel(self.inventory_timer)
            self.inventory_timer = None
        self.syncing = True
        self.sync_button.configure(text="Syncing…", state="disabled")
        def worker():
            try:
                self.events.put((battery_list(), None, time.monotonic()))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                self.events.put(([], str(exc), None))
        threading.Thread(target=worker, daemon=True).start()

    def consume(self):
        try:
            batteries, error, collected = self.events.get_nowait()
            self.syncing = False
            self.sync_button.configure(text="Refresh / F5", state="normal")
            self.inventory_error = error
            self.inventory_timer = self.after(30000, self.sync)
            if error:
                self.render_info(error)
                return
            self.inventory_updated = collected
            selected = self.batteries[self.selector.current()].get('DeviceID') if self.batteries and self.selector.current() >= 0 else None
            self.batteries = batteries[:4]
            self.inventory.delete(*self.inventory.get_children())
            for b in self.batteries:
                percent = b.get('EstimatedChargeRemaining')
                self.inventory.insert("", "end", values=(b.get("Name") or "Battery", b.get("DeviceID") or "—",
                    b.get('WindowsChemistry', chemistry_text(b.get('Chemistry'), cim=True)),
                    f"{percent}%" if isinstance(percent, (int, float)) and 0 <= percent <= 100 else "—", b.get("Status") or "Unknown"))
            self.selector['values'] = [b.get("Name") or f"Battery {i+1}" for i, b in enumerate(self.batteries)]
            if self.batteries:
                self.selector.current(next((i for i, b in enumerate(self.batteries) if b.get('DeviceID') == selected), 0))
            else:
                self.selector.set("")
            self.render_info(error)
            if len(batteries) > 4:
                self.footer.configure(text=f"PMISync found {len(batteries)} batteries; displaying the first four.")
        except queue.Empty:
            pass
        finally:
            self.consume_timer = self.after(200, self.consume)

    def render_info(self, error=None):
        self.render_dashboard_pack()
        index = self.selector.current()
        if not self.batteries or index < 0:
            self.set_text(self.info, error or "No installed batteries were reported by Windows. AC-only computers can still show power status.")
            return
        b = self.batteries[index]
        design, full = b.get("DesignCapacity"), b.get("FullChargeCapacity")
        design, full = measurement(design, True), measurement(full, True)
        health = f"{full / design * 100:.1f}%" if design and full else "Not reported"
        voltage, watts = b.get('VoltageV'), b.get('PowerW')
        cycle = b.get('CycleCount')
        details = (f"Per-pack state: {b.get('PackState', 'Unavailable')}\n\n"
                   f"Cycle count: {cycle if cycle is not None else 'Not reported'}\n\n"
                   f"Current voltage (Windows BatteryStatus): {f'{voltage:.3f} V' if voltage is not None else 'Not reported'}\n\n"
                   f"Charge/discharge power: {f'{watts:.2f} W' if watts is not None else 'Not reported'}\n\n")
        warning = error or self.inventory_error
        warning = f"Previous readings are stale: {warning}\n\n" if warning else ''
        lenovo = '\n\nLenovo cached information · Age unknown · Pack association unverified\n'
        snapshots = b.get('LenovoSnapshots', [])
        for i, snapshot in enumerate(snapshots, 1):
            lenovo += (f"\nSnapshot {i}\nDevice chemistry: {snapshot['Chemistry']}\n"
                       f"Firmware version: {snapshot['Firmware']}\n"
                       f"Design voltage (Lenovo cached): {snapshot.get('DesignVoltage', 'Not reported')}\n"
                       f"Voltage (Lenovo cached): {snapshot.get('Voltage', 'Not reported')}\n")
        if not snapshots:
            lenovo += '\nDevice chemistry: Not reported\nFirmware version: Not reported\nDesign voltage (Lenovo cached): Not reported\nVoltage (Lenovo cached): Not reported\n'
        design_voltage = measurement(b.get('DesignVoltage'), True)
        voltage_note = ('Windows reported design voltage matches the current voltage; nominal design voltage is not verified.\n\n'
                        if design_voltage is not None and voltage is not None and abs(design_voltage / 1000 - voltage) < 0.0005
                        else '')
        self.set_text(self.info, warning + f"{b.get('Name') or 'Battery'}\n\nDevice ID: {b.get('DeviceID') or 'Not reported'}\n\n"
                      + details +
                      f"Chemistry (Windows): {b.get('WindowsChemistry', chemistry_text(b.get('Chemistry'), cim=True))}\n\n"
                      f"Design capacity: {capacity(design)}\n\nFull charge capacity: {capacity(full)}\n\n"
                      f"Capacity ratio (full / design): {health}\n\nDesign voltage (Windows Win32_Battery, as reported): {voltage_text(b.get('DesignVoltage'), windows=True)}\n\n"
                      + voltage_note +
                      f"Source: {b.get('Source', 'Windows')}\n\n"
                      "Details refresh every 30 seconds or with Refresh / F5. Capacity health is the full/design ratio, not a diagnosis. Windows may omit values. Capacity and wattage are unavailable when units are relative or cannot be confirmed.\n\n"
                      + lenovo + '\n'
                      + ('Provider limitations:\n' + '\n'.join(b.get('ProviderWarnings', [])) if b.get('ProviderWarnings') else ''))

    def render_stats(self):
        levels = [r['percent'] for r in self.history if isinstance(r['percent'], (int, float))]
        summary = f"Recorded samples: {len(self.history):,}\n\n"
        if levels:
            summary += (f"Lowest recorded charge: {min(levels)}%\n\n"
                        f"Highest recorded charge: {max(levels)}%\n\n"
                        f"Average recorded charge: {sum(levels) / len(levels):.1f}%\n\n")
        else:
            summary += "Charge statistics will appear when Windows reports battery levels."
        self.set_text(self.stats, summary)
        elapsed = int(time.time() - self.started)
        first = self.history[0]['time'] if self.history else "No saved samples yet"
        self.set_text(self.exp, f"PSUM-PMI · Your power journey\n\nSession duration: {elapsed // 3600}h {(elapsed % 3600) // 60}m\n\n"
                      f"First retained sample: {first}\n\nRetained observations: {len(self.history):,}\n\n"
                      f"Current state: {self.current['state'] if self.current else 'Unavailable'}\n\n"
                      "Follow changes in power source and charge in the Timeline. Export your observations as CSV to keep a longer record.\n\n"
                      "The timeline records observations while this app is open; gaps are not estimates of battery usage.")

    def render_history(self):
        self.timeline.delete(*self.timeline.get_children())
        for r in reversed(self.history[-200:]):
            self.timeline.insert("", "end", values=(r['time'], r['source'], r['state'],
                                                       f"{r['percent']}%" if r['percent'] is not None else "—"))
        if hasattr(self, "panel"):
            self.draw_chart()

    def draw_chart(self):
        if not hasattr(self, "panel"):
            return
        self.chart.delete("all")
        width, height = max(self.chart.winfo_width(), 300), 150
        for level in (0, 50, 100):
            y = 120 - level
            self.chart.create_line(40, y, width-15, y, fill=self.muted)
            self.chart.create_text(20, y, text=str(level), fill=self.muted, font=("Segoe UI", 8))
        samples = self.history[-100:]
        segment = []
        for i, r in enumerate(samples):
            if isinstance(r['percent'], (int, float)):
                segment.extend((40 + i * (width-55) / max(len(samples)-1, 1), 120 - r['percent']))
            else:
                if len(segment) >= 4:
                    self.chart.create_line(*segment, fill=self.accent, width=3)
                segment = []
        if len(segment) >= 4:
            self.chart.create_line(*segment, fill=self.accent, width=3)
        elif len(segment) == 2:
            x, y = segment
            self.chart.create_oval(x-3, y-3, x+3, y+3, fill=self.accent, outline="")
        self.chart.create_text(width/2, 140, text="Charge % · last 100 observations (equally spaced)", fill=self.muted, font=("Segoe UI", 9))

    def save_settings(self):
        self.apply_theme()
        try:
            write_json(SETTINGS, dict(theme=self.theme.get(), interval=self.interval.get(), record=self.record.get()))
            self.footer.configure(text="Settings saved · Applied to PSUM-PMI")
        except OSError as exc:
            messagebox.showerror("Settings", str(exc))

    def export(self):
        path = filedialog.asksaveasfilename(title="Export timeline", defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="PSUM-PMI-timeline.csv")
        if path:
            try:
                with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                    writer = csv.DictWriter(stream, fieldnames=("time", "source", "state", "percent", "seconds", "saver", "present"), extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(self.history)
                self.footer.configure(text=f"Timeline exported to {path}")
            except OSError as exc:
                messagebox.showerror("Export", str(exc))

    def close(self):
        for name in ("poll_timer", "inventory_timer", "consume_timer", "freshness_timer"):
            timer = getattr(self, name, None)
            if timer is not None:
                self.after_cancel(timer)
                setattr(self, name, None)
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
