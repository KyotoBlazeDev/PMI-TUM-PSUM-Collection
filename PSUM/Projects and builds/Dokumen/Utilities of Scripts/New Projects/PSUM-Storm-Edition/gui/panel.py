"""Storm Edition battery instrument panel."""

from datetime import datetime
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import font

from components.gauge import Gauge
from src.analysis import classify
from src.telemetry import collect, demo_snapshot


CASE = '#20292b'
SCREEN = '#10191b'
TILE = '#182629'
TRACK = '#293c3f'
INK = '#e0f2eb'
MUTED = '#a5c1bf'
CYAN = '#6fe0db'
GREEN = '#abdf78'
AMBER = '#ffc570'
RED = '#ff9189'


def reading(value, unit='', precision=0, scale=1):
    return '—' if value is None else f'{value / scale:,.{precision}f}{unit}'


class Panel:
    def __init__(self, root, *, demo=False):
        self.root = root
        self.demo = demo
        self.snapshot = None
        self.source_error = None
        self.selected = None
        self.results = SimpleQueue()
        self.busy = False

        root.title('PSUM Storm Edition')
        root.configure(bg=CASE)
        usable_width = round(root.winfo_screenwidth() * .95)
        usable_height = round(root.winfo_screenheight() * .90)
        dpi_scale = float(root.tk.call('tk', 'scaling')) * 72 / 96
        # Keep the pane compact on small desktops while Tk scales the fonts.
        self.scale = min(dpi_scale, usable_width / 660, usable_height / 550)
        px = self.px
        root.geometry(f'{min(round(840 * dpi_scale), usable_width)}x'
                      f'{min(round(550 * dpi_scale), usable_height)}')
        root.minsize(min(round(660 * dpi_scale), usable_width),
                     min(round(450 * dpi_scale), usable_height))
        self.small = font.Font(root, family='Small Fonts', size=8)
        if self.small.actual('family').casefold() != 'small fonts':
            self.small = font.nametofont('TkFixedFont', root=root).copy()
        self.large = font.Font(root, family='Consolas', size=25, weight='bold')

        screen = tk.Frame(root, bg=SCREEN, padx=px(18), pady=px(14), highlightbackground=TRACK,
                          highlightthickness=1)
        screen.pack(fill='both', expand=True, padx=px(12), pady=px(12))

        header = tk.Frame(screen, bg=SCREEN)
        header.pack(fill='x')
        self.label(header, 'PSUM / STORM EDITION', color=CYAN).pack(side='left')
        self.label(header, 'SIMULATION' if demo else 'LIVE TELEMETRY',
                   color=AMBER if demo else GREEN).pack(side='right')

        controls = tk.Frame(screen, bg=SCREEN)
        controls.pack(fill='x', pady=(px(12), px(8)))
        self.label(controls, 'BATTERY PACK', color=MUTED).pack(side='left', padx=(0, px(8)))
        self.pack_name = tk.StringVar(root, 'No battery')
        self.pack_menu = tk.OptionMenu(controls, self.pack_name, 'No battery')
        self.pack_menu.configure(bg=TILE, fg=INK, font=self.small, activebackground=TRACK,
                                 activeforeground=INK, bd=0, highlightthickness=0,
                                 disabledforeground=MUTED, state='disabled')
        self.pack_menu['menu'].configure(bg=TILE, fg=INK, font=self.small)
        self.pack_menu.pack(side='left')
        self.refresh_button = self.button(controls, 'REFRESH', self.refresh)
        self.refresh_button.pack(side='right')
        self.button(controls, 'SOURCES', self.show_sources).pack(side='right', padx=px(6))

        self.identity = self.label(screen, 'Waiting for telemetry', color=MUTED, wraplength=px(580))
        self.identity.pack(fill='x', pady=(0, px(8)))

        gauges = tk.Frame(screen, bg=SCREEN)
        gauges.pack(fill='x')
        self.charge_value, self.charge_gauge = self.instrument(gauges, 'CHARGE REMAINING', 0)
        self.health_value, self.health_gauge = self.instrument(gauges, 'CAPACITY HEALTH', 1)

        metrics = tk.Frame(screen, bg=SCREEN)
        metrics.pack(fill='x', pady=(px(10), 0))
        self.metrics = {}
        for index, name in enumerate(('REMAINING', 'FULL CHARGE', 'DESIGN', 'CYCLES',
                                      'VOLTAGE', 'TEMPERATURE', 'ACTIVITY')):
            row, column = divmod(index, 4)
            metrics.columnconfigure(column, weight=1, uniform='metrics')
            tile = tk.Frame(metrics, bg=TILE, padx=px(9), pady=px(5))
            tile.grid(row=row, column=column, sticky='nsew', padx=px(2), pady=px(2))
            self.label(tile, name, color=MUTED, bg=TILE).pack(anchor='w')
            value = self.label(tile, '—', bg=TILE, wraplength=px(110))
            value.pack(anchor='w')
            self.metrics[name] = value

        self.condition = self.label(screen, '', wraplength=px(580))
        self.condition.pack(fill='x', pady=(px(8), px(4)))
        self.status = self.label(screen, '', color=MUTED, wraplength=px(580))
        self.status.pack(side='bottom', fill='x')
        root.bind('<F5>', lambda event: self.refresh())
        root.after_idle(self.refresh)

    def px(self, pixels):
        return max(1, round(pixels * self.scale))

    def label(self, parent, text, *, color=INK, bg=SCREEN, display_font=None, **options):
        return tk.Label(parent, text=text, fg=color, bg=bg, anchor='w', justify='left',
                        font=display_font or self.small, **options)

    def button(self, parent, text, command):
        return tk.Button(parent, text=text, command=command, font=self.small, bg=TILE, fg=CYAN,
                         activebackground=TRACK, activeforeground=INK, disabledforeground=MUTED,
                         highlightbackground=TRACK, highlightcolor=CYAN, relief='flat', padx=self.px(10))

    def instrument(self, parent, name, column):
        parent.columnconfigure(column, weight=1, uniform='gauges')
        tile = tk.Frame(parent, bg=TILE, padx=self.px(12), pady=self.px(8))
        tile.grid(row=0, column=column, padx=self.px(2), sticky='ew')
        self.label(tile, name, color=MUTED, bg=TILE).pack(fill='x')
        value = self.label(tile, '—', bg=TILE, display_font=self.large)
        value.pack(fill='x')
        gauge = Gauge(tile, background=TILE, track=TRACK,
                      height=self.px(24), gap=self.px(4))
        gauge.pack(fill='x')
        return value, gauge

    def refresh(self):
        if self.busy:
            return
        self.busy = True
        self.refresh_button.configure(state='disabled')
        self.status.configure(text='Reading battery telemetry…')
        Thread(target=self.read_snapshot, daemon=True).start()
        self.root.after(50, self.finish_refresh)

    def read_snapshot(self):
        try:
            snapshot = demo_snapshot() if self.demo else collect()
        except Exception as error:
            self.results.put((None, str(error)))
        else:
            self.results.put((snapshot, None))

    def finish_refresh(self):
        try:
            snapshot, error = self.results.get_nowait()
        except Empty:
            self.root.after(50, self.finish_refresh)
            return
        self.busy = False
        self.refresh_button.configure(state='normal')
        if error is not None:
            previous = ' Showing last successful sample.' if self.snapshot else ''
            self.status.configure(text=f'Refresh failed.{previous}', fg=AMBER)
            self.source_error = error
            return

        self.snapshot = snapshot
        self.source_error = None
        menu = self.pack_menu['menu']
        menu.delete(0, 'end')
        batteries = snapshot.batteries
        self.pack_menu.configure(state='normal' if batteries else 'disabled')
        for index, battery in enumerate(batteries, start=1):
            caption = f'{index:02d}  {battery.name}'
            menu.add_command(label=caption, command=lambda b=battery, c=caption: self.show_pack(b, c))
        for index, battery in enumerate(batteries, start=1):
            if self.selected in (None, battery.key):
                break
        else:
            index, battery = 1, batteries[0] if batteries else None
        self.show_pack(battery, f'{index:02d}  {battery.name}' if battery else 'No battery')

        timestamp = datetime.fromisoformat(snapshot.taken).astimezone().strftime('%H:%M:%S')
        issues = f'   /   {len(snapshot.errors)} provider queries unavailable' if snapshot.errors else ''
        self.status.configure(text=f'{timestamp}   /   {len(batteries)} pack(s){issues}',
                              fg=AMBER if snapshot.errors else MUTED)

    def show_pack(self, battery, caption):
        self.selected = battery.key if battery else None
        self.pack_name.set(caption)
        self.identity.configure(text=f'{battery.manufacturer}   /   {battery.source}' if battery
                                else 'No battery readings returned')

        charge = battery.charge if battery else None
        health = battery.health if battery else None
        condition = classify(battery) if battery else None
        health_color = {0: GREEN, 1: AMBER, 2: AMBER, 3: RED, 4: RED}.get(
            condition['severity'] if condition else None, MUTED)
        self.charge_value.configure(text=reading(charge, '%', 1), fg=CYAN)
        self.health_value.configure(text=reading(health, '%', 1), fg=health_color)
        self.charge_gauge.set(charge, CYAN)
        self.health_gauge.set(health, health_color)

        values = {}
        if battery:
            values = {
                'REMAINING': reading(battery.remaining, ' Wh', 2, 1000),
                'FULL CHARGE': reading(battery.full, ' Wh', 2, 1000),
                'DESIGN': reading(battery.design, ' Wh', 2, 1000),
                'CYCLES': reading(battery.cycles),
                'VOLTAGE': reading(battery.voltage, ' V', 2, 1000),
                'TEMPERATURE': reading(battery.temp, ' °C', 1),
                'ACTIVITY': battery.status,
            }
        for name, label in self.metrics.items():
            label.configure(text=values.get(name, '—'))
        self.condition.configure(
            text=f"{condition['label'].upper()}  /  {condition['message']}" if condition else '',
            fg=health_color,
        )

    def show_sources(self):
        window = tk.Toplevel(self.root, bg=SCREEN)
        window.title('PSUM Storm Edition / Sources')
        window.transient(self.root)
        window.geometry(f'{self.px(600)}x{self.px(290)}')
        details = tk.Text(window, bg=SCREEN, fg=INK, font=self.small, wrap='word',
                          padx=self.px(14), pady=self.px(12), relief='flat')
        scrollbar = tk.Scrollbar(window, command=details.yview)
        details.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        details.pack(fill='both', expand=True)
        lines = ['SIMULATION' if self.demo else 'WINDOWS CIM PROVIDERS']
        error = self.source_error
        if error:
            lines.extend(('', 'Latest refresh failed', error))
        if self.snapshot:
            lines.extend(('', 'Last successful sample'))
            lines.extend(f'{battery.name}  /  {battery.source}' for battery in self.snapshot.batteries)
            if not self.snapshot.batteries:
                lines.append('No battery readings returned.')
            if self.snapshot.errors:
                lines.extend(('', 'Unavailable queries'))
                lines.extend(f'{key}  /  {self.snapshot.providers.get(key, "Unavailable")}'
                             for key in self.snapshot.errors)
        elif not error:
            lines.extend(('', 'Waiting for telemetry.'))
        details.insert('1.0', '\n'.join(lines))
        details.configure(state='disabled')
        window.bind('<Escape>', lambda event: window.destroy())
