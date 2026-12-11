"""Essential Vantage Python Edition features in a PSUM dialog."""

import json
import queue
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from psum.collector.vantage_backend import snapshot, check_updates, su_helper
from psum.collector.vantage_devices import capabilities, set_power_plan, set_brightness
from psum.collector.system_wmi import collect_system_info
from psum.ui.design import SPACE, configure_device_theme, device_details
from psum.ui.widgets import bind_copy_menu


def open_vantage_view(parent):
    win = tk.Toplevel(parent)
    colors = configure_device_theme(win)
    win.title("Vantage view — PSUM Native Edition")
    win.geometry("780x620")
    win.minsize(620, 440)
    win.transient(parent)
    def device_label(parent, **options):
        options.setdefault("style", "Device.TLabel")
        return ttk.Label(parent, **options)

    def device_button(parent, **options):
        return ttk.Button(parent, style="Device.TButton", **options)

    results = queue.Queue()
    data = {}
    plans, monitors = [], []
    busy = False
    status = tk.StringVar(value="Ready")
    toolbar = ttk.Frame(win, padding=SPACE["medium"], style="Device.TFrame")
    toolbar.pack(fill="x")
    device_label(toolbar, text="Vantage view", font=win._device_fonts["title"]).pack(side="left")
    device_label(win, textvariable=status, wraplength=720, style="Device.Status.TLabel").pack(fill="x", padx=12)
    tabs = ttk.Notebook(win, style="Device.TNotebook")
    tabs.pack(fill="both", expand=True, padx=12, pady=12)
    frames, views = {}, {}
    for name in ("Overview", "Battery", "Device controls", "BIOS settings", "Updates"):
        frame = ttk.Frame(tabs, padding=SPACE["medium"], style="Device.TFrame")
        frames[name] = frame
        tabs.add(frame, text=name)
    controls = frames["Device controls"]
    device_label(controls, text="Windows power plan").pack(anchor="w")
    plan = ttk.Combobox(controls, state="readonly", style="Device.TCombobox")
    plan.pack(fill="x", pady=4)
    plan_button = device_button(controls, text="Apply power plan", state="disabled")
    plan_button.pack(anchor="w", pady=(0, 12))
    device_label(controls, text="Display brightness").pack(anchor="w")
    monitor = ttk.Combobox(controls, state="readonly", style="Device.TCombobox")
    monitor.pack(fill="x", pady=4)
    level = ttk.Combobox(controls, state="readonly", width=10, style="Device.TCombobox")
    level.pack(anchor="w", pady=4)
    brightness_button = device_button(controls, text="Apply brightness", state="disabled")
    brightness_button.pack(anchor="w", pady=(0, 12))
    scan = device_button(frames["Updates"], text="Check for Lenovo updates", state="disabled")
    scan.pack(anchor="w", pady=(0, 8))
    for name, frame in frames.items():
        holder = ttk.Frame(frame, style="Device.TFrame")
        holder.pack(fill="both", expand=True)
        text = tk.Text(holder, wrap="word", height=8, state="disabled",
                       font=win._device_fonts["body"], background=colors["surface"],
                       foreground=colors["text"], padx=SPACE["medium"], pady=SPACE["medium"],
                       relief="flat", highlightthickness=1,
                       highlightbackground=colors["border"], highlightcolor=colors["accent"],
                       spacing1=4, spacing3=4, exportselection=False)
        bind_copy_menu(text)
        scroll = ttk.Scrollbar(holder, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        views[name] = text

    def write(name, value):
        text = views[name]
        text.configure(state="normal")
        text.delete("1.0", "end")
        text.insert("end", value if isinstance(value, str) else device_details(value))
        text.configure(state="disabled")

    def select_monitor(_event=None):
        index = monitor.current()
        if index >= 0 and not busy:
            item = monitors[index]
            level.configure(values=item.get("Level") or list(range(101)))
            level.set(str(item["CurrentBrightness"]))
            brightness_button.configure(state="normal")

    def enable():
        refresh.configure(state="normal")
        plan_button.configure(state="normal" if plans else "disabled")
        brightness_button.configure(state="normal" if monitors else "disabled")
        scan.configure(state="normal" if su_helper().is_file() else "disabled")

    def run(kind, operation):
        nonlocal busy
        if busy:
            return
        busy = True
        for button in (refresh, plan_button, brightness_button, scan):
            button.configure(state="disabled")
        status.set("Reading device information…" if kind == "load" else "Working…")
        def worker():
            try:
                results.put((kind, operation(), None))
            except Exception as error:
                results.put((kind, None, str(error)))
        threading.Thread(target=worker, daemon=True).start()

    def load():
        run("load", lambda: (snapshot(), capabilities(), collect_system_info()))

    def apply_plan():
        index = plan.current()
        if index >= 0:
            guid = plans[index]["guid"]
            run("setting", lambda: set_power_plan(guid))

    def apply_brightness():
        index = monitor.current()
        if index < 0:
            return
        try:
            chosen = int(level.get())
        except ValueError:
            messagebox.showerror("Brightness", "Choose a supported brightness level.", parent=win)
            return
        instance = monitors[index]["InstanceName"]
        run("setting", lambda: set_brightness(instance, chosen))

    def export():
        if not data:
            return
        filename = filedialog.asksaveasfilename(parent=win, defaultextension=".json",
                                               filetypes=[("JSON report", "*.json")])
        if filename:
            try:
                Path(filename).write_text(json.dumps(data, indent=2), encoding="utf-8")
            except OSError as error:
                messagebox.showerror("Export failed", str(error), parent=win)

    refresh = device_button(toolbar, text="Refresh", command=load)
    refresh.pack(side="right")
    device_button(toolbar, text="Export hardware report", command=export).pack(side="right", padx=8)
    plan_button.configure(command=apply_plan)
    brightness_button.configure(command=apply_brightness)
    monitor.bind("<<ComboboxSelected>>", select_monitor)
    scan.configure(command=lambda: run("updates", check_updates))
    write("Updates", f"SU Helper installed: {su_helper().is_file()}\n\n"
          "Requires SU Helper and Commercial Vantage's System Update add-in. "
          "This requests an update scan. View scan progress and results in Commercial Vantage.")

    def poll():
        nonlocal busy
        if not win.winfo_exists():
            return
        try:
            kind, result, error = results.get_nowait()
        except queue.Empty:
            win.after(100, poll)
            return
        busy = False
        if error:
            status.set(error)
            messagebox.showerror("Operation unavailable", error, parent=win)
        elif kind == "load":
            hardware, devices, system = result
            data.update(hardware)
            data["device_capabilities"] = devices
            data["platform_role"] = system.platform_role
            write("Overview", {key: hardware[key] for key in ("system", "processor", "bios")})
            write("Battery", {"power_status": devices.get("power_status"), "battery": hardware["battery"]})
            write("BIOS settings", hardware["bios_settings"])
            write("Device controls", devices)
            plans[:] = devices.get("power_plans", {}).get("data", [])
            monitors[:] = devices.get("brightness", {}).get("data", [])
            plan.set("")
            plan.configure(values=[item["name"] for item in plans])
            if plans:
                plan.current(next((i for i, item in enumerate(plans) if item["active"]), 0))
            monitor.set("")
            level.set("")
            level.configure(values=[])
            monitor.configure(values=[item["InstanceName"] for item in monitors])
            if monitors:
                monitor.current(0)
                select_monitor()
            status.set("Loaded. Unavailable providers show their reported errors.")
        elif kind == "setting":
            load()
            win.after(100, poll)
            return
        elif kind == "updates":
            write("Updates", "Helper returned; scan completion is managed by Lenovo.\n\n" + device_details(result))
            status.set("Update scan requested. Review the helper result and Commercial Vantage.")
        enable()
        win.after(100, poll)

    win.bind("<Escape>", lambda _event: win.destroy())
    win.after(100, poll)
    load()
