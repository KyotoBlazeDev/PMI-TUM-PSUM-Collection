import json
import multiprocessing as mp
from pathlib import Path
import queue
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox, filedialog, simpledialog

from src.models import Snapshot
from src.providers import demo_snapshot
from src.analysis import classify, thermal, reliability, memory_info, odometer, health_score, readiness, age_estimate
from src.storage import update_calibration
from src.actions import thresholds, validate_thresholds
from src.worker import run_job
from src.details import battery_details, snapshot_age, threshold_diagnostics, trend_summary
from src.views import battery_sections, comprehensive_sections
from src.legacy_trend import read_original, analysis_segment, original_directory, save_interval
from .wrapped_table import WrappedTable

PAGES = [
    ('MAIN', [('overview','Battery Overview'),('analysis','Comprehensive Battery Analysis'),('memory','Memory Info'),('warranty','Warranty Info'),('export','Export Report'),('readiness','Deployment Readiness'),('bios','BIOS Update Check')]),
    ('ADVANCED TOOLS', [('static','Battery Static Data'),('cycles','Lenovo Battery Cycles'),('full','Full Charge Capacity'),('age','Battery Age Estimation'),('threshold','Battery Charge Threshold'),('calibration','Battery Calibration Policy'),('odometer','CDRT Odometer'),('diagnostics','Diagnostic Info'),('errors','Error Log Viewer'),('reliability','Battery Reliability'),('trend','Battery Health Trend'),('about','About'),('health','PSUM Health Score'),('schedule','Calibration Monitor Schedule')]),
    ('SOURCE DETAILS', [('lenovo','Lenovo Battery Data'),('cache','Lenovo Registry Cache')])]
TITLES = dict(item for _,items in PAGES for item in items)


def display(value):
    if value is None:
        return 'Unavailable'
    if isinstance(value,float):
        return f'{value:,.2f}'.rstrip('0').rstrip('.')
    if isinstance(value,(dict,list,tuple)):
        return json.dumps(value,ensure_ascii=False,default=str)
    return str(value)


class App(tk.Tk):
    def __init__(self,store,demo=False,smoke=False):
        super().__init__()
        self.store, self.demo, self.smoke = store,demo,smoke
        self.snapshot = demo_snapshot() if demo else Snapshot()
        self.job = None
        self.job_callback = None
        self.closing = False
        self.poll_id = None
        self.auto_id = None
        self.page = 'overview'
        self.selected_key = None
        self.trend_source = 'original' if (original_directory()/'battery_trend.csv').is_file() and not demo else 'local'
        self.original_key = None
        self.title('PowerSimple Utility Management — Tkinter Remake')
        self.geometry('1180x780')
        self.minsize(900,620)
        self.configure(background='#c0c0c0')
        # The Windows Segoe UI substitution can be a decorative user font.
        # Use an explicit readable family for widgets and Tk's default dialogs.
        for name in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont','TkCaptionFont','TkTooltipFont'):
            tkfont.nametofont(name).configure(family='Tahoma',size=10)
        self.option_add('*Font','TkDefaultFont')
        style = ttk.Style(self)
        theme = store.setting('theme','clam')
        style.theme_use(theme if theme in style.theme_names() else 'clam')
        style.configure('TFrame',background='#c0c0c0')
        style.configure('TLabel',background='#c0c0c0')
        style.configure('.',font=('Tahoma',10))
        style.configure('Heading.TLabel',font=('Tahoma',19,'bold'))
        style.configure('Treeview',rowheight=max(26,tkfont.nametofont('TkDefaultFont').metrics('linespace')+8),font=('Tahoma',10))
        style.configure('Treeview.Heading',font=('Tahoma',10,'bold'))
        self.mode = tk.StringVar(value=store.setting('mode','User'))
        self.status = tk.StringVar(value='Simulated demonstration data' if demo else 'Ready to read Windows providers')
        self.banner = tk.StringVar(value='DEMO — SIMULATED DATA' if demo else 'No readings collected')
        self._build()
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.bind('<F5>',lambda e:self.refresh())
        self.bind('<Control-s>',lambda e:self.export())
        self.bind('<Control-comma>',lambda e:self.settings())
        self.show_page('overview')
        self.poll_id = self.after(100,self.poll)
        if smoke:
            self.after(100,self.smoke_test)
        elif demo:
            self.schedule_auto()
        else:
            self.after(150,self.startup)

    def _build(self):
        menu = tk.Menu(self)
        file = tk.Menu(menu,tearoff=False)
        file.add_command(label='Refresh readings\tF5',command=self.refresh)
        file.add_command(label='Export report…\tCtrl+S',command=self.export)
        file.add_command(label='Settings…\tCtrl+,',command=self.settings)
        file.add_command(label='Restart as Administrator…',command=self.elevate)
        file.add_separator()
        file.add_command(label='Exit',command=self.close)
        menu.add_cascade(label='File',menu=file)
        help_menu = tk.Menu(menu,tearoff=False)
        help_menu.add_command(label='About',command=lambda:self.show_page('about'))
        menu.add_cascade(label='Help',menu=help_menu)
        self.config(menu=menu)
        header = tk.Frame(self,bg='#162c41',padx=16,pady=12)
        header.pack(fill='x')
        tk.Label(header,text='PSUM',bg='#162c41',fg='white',font=('Tahoma',23,'bold')).pack(side='left')
        tk.Label(header,text='PowerSimple Utility Management\nTkinter Remake',bg='#162c41',fg='#dfebf5',justify='left',font=('Tahoma',10)).pack(side='left',padx=18)
        self.refresh_button = ttk.Button(header,text='Refresh readings',command=self.refresh)
        self.refresh_button.pack(side='right')
        mode = ttk.Combobox(header,textvariable=self.mode,values=['User','Engineer'],state='readonly',width=10)
        mode.pack(side='right',padx=10)
        mode.bind('<<ComboboxSelected>>',self.mode_changed)
        tk.Label(self,textvariable=self.banner,anchor='w',bg='#e6edf4',fg='#162c41',padx=15,pady=7,font=('Tahoma',10,'bold')).pack(fill='x')
        body = ttk.Frame(self)
        body.pack(fill='both',expand=True,padx=10,pady=10)
        nav_frame = ttk.Frame(body)
        nav_frame.pack(side='left',fill='y',padx=(0,12))
        self.nav = ttk.Treeview(nav_frame,show='tree',selectmode='browse',height=20)
        nav_width = max(tkfont.nametofont('TkDefaultFont').measure(title) for title in TITLES.values())+60
        self.nav.column('#0',width=nav_width,stretch=False)
        scroll = ttk.Scrollbar(nav_frame,orient='vertical',command=self.nav.yview)
        self.nav.configure(yscrollcommand=scroll.set)
        self.nav.pack(side='left',fill='y')
        scroll.pack(side='right',fill='y')
        for index,(label,items) in enumerate(PAGES):
            group = self.nav.insert('','end',iid=f'group{index}',text=label,open=True)
            for key,title in items:
                self.nav.insert(group,'end',iid=key,text=title)
        self.nav.bind('<<TreeviewSelect>>',self.navigate)
        self.content = ttk.Frame(body)
        self.content.pack(fill='both',expand=True)
        ttk.Label(self.content,text='',style='Heading.TLabel').pack_forget()
        self.page_title = ttk.Label(self.content,style='Heading.TLabel')
        self.page_title.pack(anchor='w',pady=(0,6))
        self.description = ttk.Label(self.content,wraplength=800,justify='left')
        self.description.pack(anchor='w',fill='x',pady=(0,8))
        self.content.bind('<Configure>',lambda e:self.description.configure(wraplength=max(240,e.width-12)))
        self.toolbar = ttk.Frame(self.content)
        self.toolbar.pack(fill='x',pady=(0,8))
        table_frame = ttk.Frame(self.content)
        table_frame.pack(fill='both',expand=True)
        self.table = WrappedTable(table_frame,columns=('field','value','source'))
        for col,title,width in [('field','Field / check',220),('value','Value / result',340),('source','Source / provenance',210)]:
            self.table.heading(col,text=title)
            self.table.column(col,width=width,minwidth=100)
        ys = ttk.Scrollbar(table_frame,orient='vertical',command=self.table.yview)
        self.table.configure(yscrollcommand=ys.set)
        self.table.grid(row=0,column=0,sticky='nsew')
        ys.grid(row=0,column=1,sticky='ns')
        table_frame.rowconfigure(0,weight=1)
        table_frame.columnconfigure(0,weight=1)
        self.table.bind('<<TreeviewSelect>>',self.inspect_row)
        self.table.tag_configure('alert',foreground='#a11c16')
        self.table.tag_configure('good',foreground='#21623e')
        self.table.tag_configure('section',background='#dbe3eb',foreground='#162c41',font=('Tahoma',10,'bold'))
        self.detail = tk.Text(self.content,height=7,wrap='word',font=('Consolas',10),bg='#f8f8f8',relief='sunken',borderwidth=2)
        self.detail.pack(fill='x',pady=(8,0))
        self.detail.configure(state='disabled')
        footer = ttk.Frame(self)
        footer.pack(fill='x',padx=12,pady=(0,8))
        self.progress = ttk.Progressbar(footer,mode='indeterminate',length=100)
        self.progress.pack(side='right')
        ttk.Label(footer,textvariable=self.status).pack(side='left')

    def startup(self):
        if not self.store.setting('disclaimer_accepted',False):
            accepted = messagebox.askokcancel('PSUM — first launch','This independent project reads Windows and Lenovo diagnostic interfaces. It is not affiliated with or endorsed by Lenovo. ThinkPad is a Lenovo trademark.\n\nProvider readings and derived scores may be incomplete. Firmware changes require an explicit confirmation. Reports can contain hardware identifiers.\n\nAccept and open the utility?',parent=self)
            if not accepted:
                self.close()
                return
            self.store.set_setting('disclaimer_accepted',True)
        self.refresh()

    def navigate(self,event=None):
        selection = self.nav.selection()
        if selection and selection[0] in TITLES:
            self.show_page(selection[0])

    def mode_changed(self,event=None):
        self.store.set_setting('mode',self.mode.get())
        self.show_page(self.page)

    def set_detail(self,text):
        self.detail.configure(state='normal')
        self.detail.delete('1.0','end')
        self.detail.insert('1.0',text)
        self.detail.configure(state='disabled')

    def inspect_row(self,event=None):
        selection = self.table.selection()
        if selection:
            self.set_detail(self.row_details.get(selection[0],''))

    def row(self,field,value,source='',tag='',detail=None):
        compact_source = source.split(':',1)[1] if source.startswith(('root/Lenovo:','root/wmi:','root/cimv2:')) else source
        iid = self.table.insert('','end',values=(field,display(value),compact_source),tags=(tag,) if tag else ())
        self.row_details[iid] = detail or f'{field}\n\n{json.dumps(value,indent=2,ensure_ascii=False,default=str)}\n\nSource: {source or "Derived / application"}'

    def mapping(self,value,source='Derived'):
        for key,item in value.items():
            self.row(key,item,source)

    def report(self,value,source='Derived',prefix=''):
        """Readable analysis rows; raw views still retain exact provider fields."""
        for key,item in value.items():
            label = f'{prefix} · {key}' if prefix else key
            if isinstance(item,dict) and item:
                self.report(item,source,label)
            else:
                self.row(label,item,source)

    def raw(self,key):
        rows = self.snapshot.data.get(key,[])
        if not rows:
            self.row('Provider result','Unavailable',self.snapshot.providers.get(key,{}).get('reason','No records returned'),'alert')
        for i,row in enumerate(rows):
            for field,value in row.items():
                self.row(f'{i+1} · {field}',value,self.snapshot.providers.get(key,{}).get('source',key))

    def button(self,label,command):
        b = ttk.Button(self.toolbar,text=label,command=command)
        b.pack(side='left',padx=(0,7))
        if self.job:
            b.state(['disabled'])
        return b

    def battery_picker(self):
        batteries = self.snapshot.batteries
        if not batteries:
            return None
        selected = next((b for b in batteries if b.key == self.selected_key),batteries[0])
        self.selected_key = selected.key
        labels = [f'{i+1}. {b.name}' for i,b in enumerate(batteries)]
        chooser = ttk.Combobox(self.toolbar,values=labels,state='readonly',width=35)
        chooser.current(batteries.index(selected))
        chooser.pack(side='right')
        def choose(event):
            self.selected_key = batteries[chooser.current()].key
            self.show_page(self.page)
        chooser.bind('<<ComboboxSelected>>',choose)
        return selected

    def show_page(self,page):
        self.page = page
        self.page_title.config(text=TITLES[page])
        self.table.delete(*self.table.get_children())
        self.row_details = {}
        for child in self.toolbar.winfo_children():
            child.destroy()
        self.description.config(text='Select a row to inspect its complete value and source. F5 refreshes readings.')
        self.set_detail('All readings are a timestamped snapshot. Unavailable does not establish that hardware or software is absent.')
        snap,bs = self.snapshot,self.snapshot.batteries
        freshness = snapshot_age(snap.taken)
        if freshness['state'] != 'RECENT':
            self.row('Snapshot freshness',freshness,'Collection age; EC sample age unknown','alert')
        if page == 'analysis':
            for title,fields,source in comprehensive_sections(snap):
                self.row(f'[ {title} ]','',source,'section')
                self.mapping(fields,source)
        elif page in ('overview','full','reliability','age'):
            if not bs:
                self.row('Battery telemetry','Unavailable — refresh readings to query providers.','Windows / Lenovo','alert')
            for b in bs:
                result = classify(b)
                if page in ('overview','full'):
                    self.row('Battery #',b.raw.get('BatteryID',b.name),b.source)
                else:
                    self.row(b.name,result['label'],b.source,'alert' if (result['severity'] or 0) > 0 else '',result['message'])
                if page in ('overview','full'):
                    for title,fields in battery_sections(b):
                        self.row(f'[ {title} ]','',b.source,'section')
                        self.mapping(fields,b.source)
                if page == 'reliability':
                    self.report(reliability(b),'Original policy / derived')
                if page == 'age':
                    self.mapping(age_estimate(b,self.store.history(b.key)),'Usage models / local history')
                if self.mode.get() == 'Engineer':
                    self.mapping(b.raw,b.source+' / raw')
            if page == 'age':
                self.button('Read Windows capacity history',lambda:self.start_job('history',(),self.show_result))
                self.description.config(text='Age is a usage-model estimate. Historical Windows packs cannot be assigned to a current battery without identity evidence.')
        elif page == 'memory':
            modules = snap.data.get('memory',[])
            info = memory_info(modules)
            self.row('[ Memory Information - Win32_PhysicalMemory ]','','Windows WMI','section')
            self.mapping({'Total RAM (GB)':info['total_gb'],'Module Count':info['modules'],'Speed Mismatch':'Yes' if info['speed_mismatch'] else 'No'},'Win32_PhysicalMemory')
            for index,module in enumerate(modules):
                self.row(f'[ Memory Module Details · Module #{index} ]','','Win32_PhysicalMemory','section')
                self.mapping({'Location':module.get('DeviceLocator'),'Capacity (bytes)':module.get('Capacity'),'Speed (MHz)':module.get('Speed'),'Manufacturer':module.get('Manufacturer')},'Win32_PhysicalMemory')
            if self.mode.get() == 'Engineer':
                self.raw('memory')
        elif page == 'warranty':
            self.raw('warranty')
            self.raw('warranty_info')
        elif page == 'static':
            self.raw('static')
        elif page == 'lenovo':
            self.description.config(text='Direct root/Lenovo:Lenovo_Battery records, independent of ACPI fallback and registry cache. Raw property names are preserved.')
            self.row('Collected at',snap.taken,'UTC; not an EC sample timestamp')
            self.report(snap.providers.get('lenovo_battery',{'status':'Not queried'}),'Provider query')
            self.raw('lenovo_battery')
        elif page == 'cache':
            self.description.config(text='Read-only registry evidence. Cache age, current battery association and hardware enforcement are unknown. This is separate from Lenovo_Battery WMI.')
            self.raw('registry')
        elif page == 'cycles':
            self.raw('odometer')
            for b in bs:
                self.row(b.name+' · cycles',b.cycles,b.source)
        elif page == 'odometer':
            self.mapping(odometer(snap.data.get('odometer',[])),'Lenovo_Odometer / derived')
            self.raw('odometer')
        elif page == 'readiness':
            self.report(readiness(snap),'Original policy / derived')
        elif page == 'health':
            self.report(health_score(snap),'Original policy / derived')
        elif page == 'threshold':
            self.description.config(text='Firmware-reported settings and registry cache are shown separately. Writes require confirmation and may require Administrator privileges and a reboot.')
            self.mapping(thresholds(snap.data.get('bios_settings',[])),'Lenovo_BiosSetting')
            diagnostics = threshold_diagnostics(snap)
            for label,value in diagnostics.items():
                if isinstance(value,list):
                    if not value:
                        self.row(label,'No records in this snapshot; inspect query status.','Support evidence')
                    for index,item in enumerate(value,1):
                        self.report(item,'Read-only support evidence',f'{label} {index}')
                else:
                    self.row(label,value,'Read-only support evidence')
            self.button('Change firmware thresholds…',self.threshold_dialog)
        elif page == 'calibration':
            self.description.config(text='Observation policy only. This utility never forces a deep discharge or starts a gauge-reset cycle.')
            self.mapping({'Cooldown days':60,'Required observations':5,'Significant FCC change (%)':5,'Minimum charge (%)':100,'Observation spacing hours':6,'Maximum observation window hours':168,'Stable variance (%)':2,'Failed attempts before fresh series':3},'Original calibration policy')
            for b in bs:
                state = update_calibration(b,{}) if self.demo else self.store.calibration(b.key)
                self.report(state,'Simulated baseline' if self.demo else 'Local FCC observations',b.name)
        elif page == 'trend':
            source = ttk.Combobox(self.toolbar,values=['Original script CSV','GUI local history'],state='readonly',width=21)
            source.current(0 if self.trend_source == 'original' else 1)
            source.pack(side='left',padx=(0,7))
            def change_source(event):
                self.trend_source = 'original' if source.current() == 0 else 'local'
                self.show_page('trend')
            source.bind('<<ComboboxSelected>>',change_source)
            self.button('Open trend chart',self.trend_chart)
            self.button('Change interval…',self.interval_dialog)
            if self.trend_source == 'original':
                original = read_original()
                keys = list(original['groups'])
                if self.original_key not in keys:
                    self.original_key = keys[0] if keys else None
                chooser = ttk.Combobox(self.toolbar,values=[f'Battery: {original["groups"][k][-1].get("battery_id")} (Index {k.split(":")[-1]})' for k in keys],state='readonly',width=24)
                if self.original_key:
                    chooser.current(keys.index(self.original_key))
                chooser.pack(side='right')
                def choose_original(event):
                    self.original_key = keys[chooser.current()]
                    self.show_page('trend')
                chooser.bind('<<ComboboxSelected>>',choose_original)
                history = original['groups'].get(self.original_key,[])
                self.row('Log file',original['path'],'Original script; CSV is read-only')
                self.row('Log status',original['status'],'Original CSV')
                seconds = original['interval_seconds']
                self.row('Log interval',self.interval_text(seconds),'Original config.json')
                segment,metadata = analysis_segment(history)
                self.mapping(metadata,'Original replacement checks')
                if self.original_key:
                    self.mapping(trend_summary(segment,self.original_key),'After validated replacement; event observation included')
                for error in original['errors']:
                    self.row('Log read warning',error,'Original CSV','alert')
                self.description.config(text='Original saved history, grouped by BatteryIndex. All recorded events remain visible; only validated replacements limit the analysis period. CSV records are not modified.')
            else:
                b = self.battery_picker()
                self.row('Log file',str(self.store.path),'GUI local history')
                self.row('Log interval',self.interval_text(self.store.trend_interval()),'GUI override or original config default')
                history = self.store.history(b.key) if b else []
                if b:
                    self.mapping(trend_summary(history,b.key),'Selected battery history / derived')
            if not history:
                self.row('History','No recorded observations for this battery. Demo data is never recorded.','Local SQLite')
            if len(history) > 500:
                self.row('Visible history','Latest 500 observations; analysis and exports use the complete selected history.','Display limit')
            for r in history[-500:]:
                self.row(r.get('original_time',r['time']),{'Health%':r['health'],'FullChg':r['full'],'Cycles':r['cycles'],'Event':r.get('event','')},r['source'],detail=json.dumps(r,indent=2,ensure_ascii=False,default=str))
        elif page == 'diagnostics':
            self.row('Collected at',snap.taken,'UTC')
            self.mapping(freshness,'Snapshot collection age; EC sample age unknown')
            self.row('Data folder',str(self.store.directory),'Local')
            for key,value in snap.providers.items():
                self.row(key,value,value.get('source',''),'alert' if value.get('status') == 'Unavailable' else '')
            for key in ('system','product','bios','os','services','power_devices','registry','win_battery','status'):
                self.raw(key)
        elif page == 'errors':
            errors = self.store.errors()+snap.errors
            if not errors:
                self.row('Error log','No recorded provider errors.','Local / session')
            for e in errors:
                self.row(e.get('time',snap.taken),e.get('message'),e.get('source'),'alert')
        elif page == 'bios':
            self.raw('bios')
            self.button('Check Lenovo catalog online',lambda:self.online_bios())
            self.description.config(text='Explicit online lookup of Lenovo’s machine-type catalog. BIOS installation is not part of this check.')
        elif page == 'schedule':
            self.description.config(text='Separate Python observation task: daily 03:15 local time, up to 30 minutes random delay. Runs only while the installing user is logged in.')
            self.button('Read task status',lambda:self.task_action('status'))
            self.button('Install / update task…',lambda:self.task_action('install'))
            self.button('Remove task…',lambda:self.task_action('remove'))
            self.row('Task name','PSUM Python Calibration Monitor','Windows Task Scheduler')
            self.row('Action','Native Python --calibration-monitor','Does not depend on PowerShell')
        elif page == 'export':
            self.description.config(text='Save a local report. JSON/text include raw hardware identifiers and diagnostics; CSV exports trend history only. Review before sharing.')
            self.button('Save report…',self.export)
            self.row('Available formats','Text report (.txt), structured report (.json), history (.csv)','Local files')
            self.row('Snapshot time',snap.taken,'UTC')
        elif page == 'about':
            self.mapping({'Application':'PowerSimple Utility Management','Edition':'Tkinter Remake','Based on':'PowerSimple_Utility_Management.ps1','Approach':'Preserve the original menus, screen sections, field labels and diagnostic policies; adapt interaction to Tkinter.','Runtime':'Python 3.12+; pywin32 for Windows COM','Affiliation':'Independent project. Not affiliated with or endorsed by Lenovo. ThinkPad is a Lenovo trademark.','Limitations':'Confirmed status/parsing fixes are retained. Scores and age models remain derived heuristics.','Storage':'Existing project-local records are preserved. Original LenovoUtility files and other PSUM editions are not migrated automatically.'},'Application')

    def refresh(self):
        if self.demo:
            self.status.set('Demo mode uses simulated readings; firmware and scheduler changes are disabled.')
            return
        self.start_job('collect',(),self.receive_snapshot)

    def elevate(self):
        import ctypes
        import os
        import subprocess
        import sys
        if os.name != 'nt' or self.demo:
            messagebox.showinfo('Administrator access','Administrator restart is available for live Windows collection.',parent=self)
            return
        if self.job:
            messagebox.showinfo('Job in progress','Wait for the current job before restarting.',parent=self)
            return
        root = Path(__file__).resolve().parents[1]
        parameters = subprocess.list2cmdline([str(root/'main.py'),'--data-dir',str(self.store.directory.resolve())])
        result = ctypes.windll.shell32.ShellExecuteW(None,'runas',sys.executable,parameters,str(root),1)
        if result <= 32:
            messagebox.showerror('Administrator restart','Elevation was declined or could not be started. This window remains open.',parent=self)
        else:
            self.close()

    def start_job(self,kind,args,callback):
        if self.job:
            self.status.set('A job is already running. Wait for completion or close the application to cancel.')
            return
        ctx = mp.get_context('spawn')
        self.events = ctx.Queue()
        self.job = ctx.Process(target=run_job,args=(self.events,kind,args,str(self.store.directory)),daemon=True)
        self.job_kind = kind
        self.job_started = time.monotonic()
        self.job_callback = callback
        self.job.start()
        self.refresh_button.state(['disabled'])
        for child in self.toolbar.winfo_children():
            if isinstance(child,ttk.Button):
                child.state(['disabled'])
        self.progress.start(12)
        self.status.set('Working…')

    def finish_job(self):
        process = self.job
        self.job = None
        if process:
            process.join(timeout=.1)
            if process.is_alive():
                process.terminate()
                process.join(timeout=.5)
        self.events.close()
        self.progress.stop()
        self.progress['value'] = 0
        self.refresh_button.state(['!disabled'])
        for child in self.toolbar.winfo_children():
            if isinstance(child,ttk.Button):
                child.state(['!disabled'])

    def poll(self):
        if self.closing:
            return
        if self.job:
            completed = False
            while True:
                try:
                    kind,value = self.events.get_nowait()
                except queue.Empty:
                    break
                if kind == 'progress':
                    self.status.set(value)
                else:
                    callback = self.job_callback
                    self.finish_job()
                    completed = True
                    if kind == 'error':
                        self.status.set(value)
                        messagebox.showerror('PSUM action failed',value,parent=self)
                    else:
                        self.status.set('Completed')
                        callback(value)
                    self.schedule_auto()
                    break
            if not completed and self.job and not self.job.is_alive() and time.monotonic()-self.job_started > 3:
                self.finish_job()
                self.status.set('Worker exited unexpectedly; no result was returned.')
                messagebox.showerror('PSUM worker stopped','The background process exited without a result. Inspect Python dependencies and retry.',parent=self)
                self.schedule_auto()
            if not completed and self.job and time.monotonic()-self.job_started > 120:
                action = self.job_kind
                self.finish_job()
                self.status.set('Provider/action timed out; worker stopped.')
                messagebox.showerror('PSUM timeout',f'{action} exceeded 120 seconds. Partial firmware or scheduler changes may exist if a write was in progress; refresh and inspect before retrying.',parent=self)
                self.schedule_auto()
        if not self.closing:
            self.poll_id = self.after(100,self.poll)

    def receive_snapshot(self,snapshot):
        self.snapshot = snapshot
        labels = [classify(b)['label'] for b in snapshot.batteries]
        self.banner.set(f'{len(labels)} battery pack(s) · '+', '.join(labels)+f' · Captured {snapshot.taken}' if labels else 'Battery readings unavailable — inspect Diagnostic Info')
        self.show_page(self.page)

    def show_result(self,value):
        win = tk.Toplevel(self)
        win.title('PSUM — action result')
        win.geometry('800x520')
        frame = ttk.Frame(win,padding=12)
        frame.pack(fill='both',expand=True)
        text = tk.Text(frame,wrap='word',font=('Consolas',10))
        scrollbar = ttk.Scrollbar(frame,command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right',fill='y')
        text.pack(fill='both',expand=True)
        text.insert('1.0',json.dumps(value,indent=2,ensure_ascii=False,default=str))
        text.configure(state='disabled')

    def online_bios(self):
        if self.demo:
            messagebox.showinfo('Demonstration','Online checks require real machine-type telemetry.',parent=self)
            return
        self.start_job('bios',(self.snapshot,),self.show_result)

    def export(self):
        path = filedialog.asksaveasfilename(parent=self,title='Save local PSUM report — review identifiers before sharing',defaultextension='.txt',filetypes=[('Text report','*.txt'),('JSON report','*.json'),('Trend history CSV','*.csv')])
        if path:
            self.start_job('export',(path,self.snapshot),lambda result:messagebox.showinfo('Report saved',result,parent=self))

    def threshold_dialog(self):
        if self.demo:
            messagebox.showinfo('Demonstration','Firmware writes are disabled for simulated data.',parent=self)
            return
        current = thresholds(self.snapshot.data.get('bios_settings',[]))
        if any(not current[k] or current[k].get('ambiguous') for k in ('start','stop')):
            messagebox.showerror('Unavailable','Both unique firmware start and stop settings must be readable. Registry cache cannot authorize a firmware write.',parent=self)
            return
        win = tk.Toplevel(self)
        win.title('Change battery firmware thresholds')
        win.transient(self)
        win.grab_set()
        frame = ttk.Frame(win,padding=18)
        frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Changes may require Administrator privileges and a reboot.\nFirmware can reject paired writes; enforcement remains unverified.',wraplength=470).grid(row=0,column=0,columnspan=2,pady=(0,12))
        values = []
        for row,(label,default,secret) in enumerate([('Start (%)',current['start']['value'],False),('Stop (%)',current['stop']['value'],False),('Supervisor password (if set)','',True)],1):
            ttk.Label(frame,text=label).grid(row=row,column=0,sticky='w',pady=5)
            value = tk.StringVar(value=str(default))
            ttk.Entry(frame,textvariable=value,show='*' if secret else '').grid(row=row,column=1,padx=10,pady=5)
            values.append(value)
        def commit():
            try:
                start,stop = int(values[0].get()),int(values[1].get())
                validate_thresholds(start,stop)
                password = values[2].get()
                if ',' in password:
                    raise ValueError('The WMI password format does not support commas.')
            except ValueError as exc:
                messagebox.showerror('Invalid thresholds',str(exc),parent=win)
                return
            changes = [(kind,value) for kind,value in [('start',start),('stop',stop)] if current[kind]['value'] != value]
            if not changes:
                messagebox.showinfo('No changes','Values match the current snapshot. Nothing was written.',parent=win)
                win.destroy()
                return
            summary = '\n'.join(f'{current[kind]["name"]}: {current[kind]["value"]}% → {value}%' for kind,value in changes)
            if messagebox.askyesno('Confirm firmware write',f'{summary}\n\nWrite these changes to firmware? Only changed values are staged, then saved once. A partial failure may leave staged firmware settings.',parent=win):
                values[2].set('')
                win.destroy()
                self.start_job('threshold',(start,stop,password),self.show_result)
        ttk.Button(frame,text='Review and write…',command=commit).grid(row=4,column=0,pady=12)
        ttk.Button(frame,text='Cancel',command=win.destroy).grid(row=4,column=1,pady=12)

    def task_action(self,operation):
        if self.demo:
            messagebox.showinfo('Demonstration','Scheduler access is disabled in demo mode.',parent=self)
            return
        if operation != 'status' and not messagebox.askyesno('Confirm scheduled task change',f'{operation.capitalize()} the PSUM Python calibration observation task?\n\nThis changes Windows Task Scheduler. Installing the elevated task may require Administrator privileges.',parent=self):
            return
        self.start_job('schedule',(operation,),self.show_result)

    def interval_dialog(self):
        seconds = read_original()['interval_seconds'] if self.trend_source == 'original' else self.store.trend_interval()
        value = simpledialog.askstring('Trend recording interval','Interval HH:MM:SS (at least 00:01:00):',initialvalue=self.interval_text(seconds or 86400),parent=self)
        if value is None:
            return
        try:
            parts = value.split(':')
            h,m,s = map(int,parts)
            if h < 0 or not 0 <= m <= 59 or not 0 <= s <= 59 or h*3600+m*60+s < 60:
                raise ValueError()
            if self.trend_source == 'original':
                save_interval(h*3600+m*60+s)
            else:
                self.store.set_setting('trend_interval_seconds',h*3600+m*60+s)
            self.show_page('trend')
        except (ValueError,OSError) as exc:
            messagebox.showerror('Interval not saved',f'Use HH:MM:SS, at least one minute.\n{exc}',parent=self)

    @staticmethod
    def interval_text(seconds):
        if seconds is None:
            return 'Unavailable'
        h,remainder = divmod(int(seconds),3600)
        m,s = divmod(remainder,60)
        return f'{h:02}:{m:02}:{s:02}'

    def trend_chart(self):
        if self.trend_source == 'original':
            rows,_ = analysis_segment(read_original()['groups'].get(self.original_key,[]))
        else:
            rows = self.store.history(self.selected_key) if self.selected_key else []
        rows = [r for r in rows if r['health'] is not None]
        if len(rows) < 2:
            messagebox.showinfo('Trend chart','At least two valid observations for the selected battery are required.',parent=self)
            return
        win = tk.Toplevel(self)
        win.title('Battery capacity health — selected analysis period')
        win.geometry('850x450')
        canvas = tk.Canvas(win,bg='white',highlightthickness=0)
        canvas.pack(fill='both',expand=True)
        from datetime import datetime
        dates = [datetime.fromisoformat(r['time']).timestamp() for r in rows]
        def draw(event=None):
            canvas.delete('all')
            w,h = max(canvas.winfo_width(),400),max(canvas.winfo_height(),250)
            maximum = max(110,max(r['health'] for r in rows)+5)
            for mark in (0,20,40,60,80,100):
                y = h-50-mark/maximum*(h-85)
                canvas.create_line(60,y,w-25,y,fill='#e2e6ea')
                canvas.create_text(45,y,text=f'{mark}%',anchor='e')
            points = []
            for date,row in zip(dates,rows):
                x = 60+(date-dates[0])/max(1,dates[-1]-dates[0])*(w-90)
                y = h-50-row['health']/maximum*(h-85)
                points.extend((x,y))
                canvas.create_oval(x-3,y-3,x+3,y+3,fill='#175b87',outline='')
            canvas.create_line(*points,fill='#175b87',width=2)
            canvas.create_text(60,h-25,text=rows[0]['time'][:10],anchor='w')
            canvas.create_text(w-25,h-25,text=rows[-1]['time'][:10],anchor='e')
            canvas.create_text(w/2,15,text='Full-charge capacity / design capacity · derived (%)',font=('Segoe UI',11,'bold'))
        canvas.bind('<Configure>',draw)

    def settings(self):
        win = tk.Toplevel(self)
        win.title('PSUM settings')
        frame = ttk.Frame(win,padding=18)
        frame.pack()
        ttk.Label(frame,text='Automatic refresh (seconds; 0 = manual, minimum 60)').grid(row=0,column=0,sticky='w')
        refresh = tk.StringVar(value=str(self.store.setting('refresh_seconds',0)))
        ttk.Entry(frame,textvariable=refresh,width=12).grid(row=0,column=1,padx=10,pady=8)
        ttk.Label(frame,text='Tk theme').grid(row=1,column=0,sticky='w')
        theme = tk.StringVar(value=ttk.Style(self).theme_use())
        ttk.Combobox(frame,values=ttk.Style(self).theme_names(),textvariable=theme,state='readonly',width=12).grid(row=1,column=1,padx=10,pady=8)
        def save():
            try:
                seconds = int(refresh.get())
                if seconds != 0 and seconds < 60:
                    raise ValueError()
            except ValueError:
                messagebox.showerror('Invalid interval','Use 0 or an integer of at least 60 seconds.',parent=win)
                return
            self.store.set_setting('refresh_seconds',seconds)
            self.store.set_setting('theme',theme.get())
            ttk.Style(self).theme_use(theme.get())
            win.destroy()
            self.schedule_auto()
        ttk.Button(frame,text='Save',command=save).grid(row=2,column=1,pady=10)

    def schedule_auto(self):
        if self.auto_id:
            self.after_cancel(self.auto_id)
            self.auto_id = None
        seconds = self.store.setting('refresh_seconds',0)
        if seconds and not self.demo and not self.closing:
            self.auto_id = self.after(max(60,seconds)*1000,self.refresh)

    def smoke_test(self):
        try:
            for page in TITLES:
                self.show_page(page)
                self.update_idletasks()
                assert self.table.get_children(),page+' has no content'
            self.show_page('overview')
            self.update_idletasks()
            print(f'GUI_SMOKE_OK: all {len(TITLES)} pages rendered; simulated data; no hardware writes',flush=True)
        finally:
            self.close()

    def close(self):
        if self.closing:
            return
        self.closing = True
        for timer in (self.poll_id,self.auto_id):
            if timer:
                self.after_cancel(timer)
        if self.job:
            self.finish_job()
        self.destroy()
