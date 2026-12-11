"""Explicit user actions: native firmware COM methods, scheduler, reports and catalog."""
from dataclasses import asdict
from datetime import datetime, timedelta
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

from .analysis import classify, reliability, health_score, readiness
from .models import number
from .details import trend_summary, threshold_diagnostics, snapshot_age

TASK_NAME = 'PSUM Python Calibration Monitor'


def thresholds(rows):
    result = {'start': None, 'stop': None, 'raw': []}
    for row in rows:
        raw = str(row.get('CurrentSetting', ''))
        if 'charge' in raw.lower() or 'threshold' in raw.lower():
            result['raw'].append(raw)
        parts = raw.split(',')
        if len(parts) < 2:
            continue
        name, value = parts[0].strip(), number(parts[1])
        if 'threshold' not in name.lower() and 'charge' not in name.lower():
            continue
        kind = 'start' if re.search(r'start|begin', name, re.I) else 'stop' if re.search(r'stop|end', name, re.I) else None
        if kind and value is not None and value.is_integer() and 1 <= value <= 100:
            # Ambiguous firmware keys must never be selected silently.
            if result[kind] is not None:
                result[kind] = {'ambiguous': True}
            else:
                result[kind] = {'name':name, 'value':int(value)}
    return result


def validate_thresholds(start, stop):
    if isinstance(start, bool) or isinstance(stop, bool) or not isinstance(start,int) or not isinstance(stop,int) or not 1 <= start < stop <= 100:
        raise ValueError('Thresholds must be integers with 1 <= start < stop <= 100.')


def set_thresholds(start, stop, password='', wmi=None):
    validate_thresholds(start,stop)
    if ',' in password:
        raise ValueError('Supervisor password cannot contain commas in the WMI format.')
    import pythoncom
    pythoncom.CoInitialize()
    try:
        if wmi is None:
            from .providers import Wmi
            wmi = Wmi()
        current = thresholds(wmi.query('root/wmi','Lenovo_BiosSetting'))
        if any(not current[k] or current[k].get('ambiguous') for k in ('start','stop')):
            raise RuntimeError('Both unique start and stop firmware settings must be readable before writing.')
        changes = [(kind,value) for kind,value in [('start',start),('stop',stop)] if current[kind]['value'] != value]
        if not changes:
            return {'result':'No changes requested; no firmware methods were called.','readback':current}
        service = wmi.connection('root/wmi')
        setter = next(iter(service.ExecQuery('SELECT * FROM Lenovo_SetBiosSetting')))
        saver = next(iter(service.ExecQuery('SELECT * FROM Lenovo_SaveBiosSettings')))
        # Stage both values before one commit. Any failure stops before SaveBiosSettings.
        def invoke(obj, method, parameter):
            definition = obj.Methods_.Item(method)
            args = definition.InParameters.SpawnInstance_()
            args.Properties_.Item('parameter').Value = parameter
            result = obj.ExecMethod_(method, args)
            code = str(result.Properties_.Item('return').Value)
            if code.lower() != 'success':
                raise RuntimeError(f'{method} returned {code}; no success is assumed. Firmware may retain staged changes.')
        auth = ','+password+',ascii,us' if password else ''
        for kind,value in changes:
            invoke(setter,'SetBiosSetting',f'{current[kind]["name"]},{value}{auth}')
        invoke(saver,'SaveBiosSettings',password+',ascii,us' if password else '')
        return {'result':'Firmware returned Success for staging and saving. Reboot may be required.', 'readback':thresholds(wmi.query('root/wmi','Lenovo_BiosSetting')), 'note':'Readback is reported configuration, not proof of charge enforcement.'}
    finally:
        if 'service' in locals():
            del service
        if 'setter' in locals():
            del setter
        if 'saver' in locals():
            del saver
        if wmi is not None:
            del wmi
        import gc
        gc.collect()
        pythoncom.CoUninitialize()


def schedule(operation, python_exe=None):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        service = win32com.client.Dispatch('Schedule.Service')
        service.Connect()
        folder = service.GetFolder('\\')
        if operation == 'remove':
            folder.DeleteTask(TASK_NAME,0)
            return {'status':'Removed', 'task':TASK_NAME}
        if operation == 'status':
            try:
                task = folder.GetTask(TASK_NAME)
                return {'task':TASK_NAME, 'enabled':bool(task.Enabled), 'next_run':str(task.NextRunTime), 'last_result':task.LastTaskResult, 'xml':task.Xml}
            except pythoncom.com_error as exc:
                return {'status':'Unavailable or not installed', 'reason':str(exc)}
        if operation != 'install':
            raise ValueError('Unknown scheduler operation')
        root = Path(__file__).resolve().parents[1]
        exe = Path(python_exe or sys.executable).resolve()
        if not exe.is_file():
            raise ValueError('Python executable is unavailable')
        task = service.NewTask(0)
        task.RegistrationInfo.Description = 'Observe PSUM Python FCC validation daily. Does not initiate calibration.'
        task.Principal.LogonType = 3  # interactive token; no stored credentials
        task.Principal.RunLevel = 1
        trigger = task.Triggers.Create(2)
        tomorrow = datetime.now().replace(hour=3,minute=15,second=0,microsecond=0)
        if tomorrow <= datetime.now():
            tomorrow += timedelta(days=1)
        trigger.StartBoundary = tomorrow.isoformat()
        trigger.DaysInterval = 1
        trigger.RandomDelay = 'PT30M'
        task.Settings.StartWhenAvailable = True
        task.Settings.ExecutionTimeLimit = 'PT5M'
        task.Settings.MultipleInstances = 2
        action = task.Actions.Create(0)
        action.Path = str(exe)
        action.Arguments = subprocess.list2cmdline([str(root/'main.py'),'--calibration-monitor'])
        action.WorkingDirectory = str(root)
        user = win32com.client.Dispatch('WScript.Network').UserDomain+'\\'+win32com.client.Dispatch('WScript.Network').UserName
        folder.RegisterTaskDefinition(TASK_NAME,task,6,user,'',3)
        return {'status':'Installed', 'task':TASK_NAME, 'schedule':'Daily 03:15 local time with up to 30 minutes random delay; logged-in user only.'}
    finally:
        pythoncom.CoUninitialize()


def export_report(path, snapshot, store):
    target = Path(path)
    data = {'application':'PSUM Python Tkinter', 'snapshot':asdict(snapshot), 'analysis':[{'battery':b.key, 'classification':classify(b), 'reliability':reliability(b)} for b in snapshot.batteries], 'health_score':health_score(snapshot), 'deployment':readiness(snapshot), 'history':store.history(), 'calibration':{b.key:store.calibration(b.key) for b in snapshot.batteries}, 'errors':store.errors()}
    data['snapshot_collection_age'] = snapshot_age(snapshot.taken)
    data['threshold_diagnostics'] = threshold_diagnostics(snapshot)
    data['trend_analysis'] = {b.key:trend_summary(data['history'],b.key) for b in snapshot.batteries}
    if target.suffix.lower() == '.json':
        target.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
    elif target.suffix.lower() == '.csv':
        rows = data['history']
        with target.open('w',newline='',encoding='utf-8-sig') as stream:
            writer = csv.DictWriter(stream,fieldnames=['time','key','full','design','health','cycles','charge','source'])
            writer.writeheader()
            for row in rows:
                writer.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for k,v in row.items()})
    else:
        target.write_text('POWERSIMPLE UTILITY MANAGEMENT — PYTHON\nLocal diagnostic report; may contain hardware identifiers.\n\n'+json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
    return str(target)


def capacity_history():
    with tempfile.TemporaryDirectory(prefix='psum-history-') as directory:
        path = Path(directory)/'history.xml'
        result = subprocess.run(['powercfg.exe','/batteryreport','/XML','/OUTPUT',str(path)],capture_output=True,text=True,timeout=60,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout or 'powercfg failed')
        root = ET.parse(path).getroot()
        # Ignore XML namespace prefixes, which vary across Windows releases.
        for element in root.iter():
            element.tag = element.tag.rsplit('}',1)[-1]
        rows = []
        for entry in root.findall('.//HistoryEntry'):
            row = {child.tag:child.text for child in entry}
            full, design = number(row.get('FullChargeCapacity')), number(row.get('DesignCapacity'))
            if full is not None and design is not None and full > 0 and design > 0:
                rows.append({'time':row.get('LocalStartDate') or row.get('StartDate'), 'full':full, 'design':design, 'health':full/design*100, 'cycles':number(row.get('CycleCount'))})
        return {'source':'Windows powercfg XML; historical pack identity may be unknown, not merged with current battery history.', 'entries':rows}


def version(value):
    match = re.search(r'\(\s*(\d+(?:\.\d+)+)',value) or re.search(r'(\d+(?:\.\d+)+)',value)
    if not match:
        return None
    parts = tuple(int(x) for x in match[1].split('.'))
    return parts+(0,)*(4-len(parts))


def bios_catalog(snapshot):
    products = snapshot.data.get('product',[])
    mtm = str(products[0].get('Name',''))[:4].upper() if products else ''
    if not re.fullmatch(r'[A-Z0-9]{4}',mtm):
        raise ValueError('A valid four-character machine type is unavailable.')
    os_rows = snapshot.data.get('os',[])
    build = number(os_rows[0].get('BuildNumber')) if os_rows else None
    if build is None:
        raise ValueError('Windows build unavailable; catalog selection cannot be verified.')
    url = f'https://download.lenovo.com/catalog/{mtm}_Win{11 if build >= 22000 else 10}.xml'
    def fetch(location):
        parsed = urllib.parse.urlparse(location)
        if parsed.scheme != 'https' or parsed.hostname != 'download.lenovo.com':
            raise ValueError('Catalog URL must use HTTPS on download.lenovo.com.')
        with urllib.request.urlopen(location,timeout=20) as response:
            final = urllib.parse.urlparse(response.geturl())
            if final.scheme != 'https' or final.hostname != 'download.lenovo.com':
                raise ValueError('Unexpected catalog redirect.')
            raw = response.read(8*1024*1024+1)
            if len(raw) > 8*1024*1024:
                raise ValueError('Catalog exceeds size limit')
            tree = ET.fromstring(raw.lstrip(b'\xef\xbb\xbf'))
            for el in tree.iter():
                el.tag = el.tag.rsplit('}',1)[-1].lower()
            return tree
    catalog = fetch(url)
    candidates = [p for p in catalog.findall('.//package') if 'bios' in (p.findtext('category') or '').lower()]
    if not candidates:
        raise ValueError('No BIOS package in catalog')
    location = candidates[0].findtext('location')
    descriptor = fetch(urllib.parse.urljoin(url,location or ''))
    latest = descriptor.get('version') or descriptor.findtext('version')
    installed = str(snapshot.data.get('bios',[{}])[0].get('SMBIOSBIOSVersion','Unknown'))
    a,b = version(installed),version(latest or '')
    return {'installed':installed,'latest':latest, 'release_date':descriptor.findtext('releasedate'), 'comparison':'Unavailable' if a is None or b is None else 'Update available' if b > a else 'Installed is current or newer', 'catalog':url, 'descriptor':location, 'note':'Catalog lookup only; nothing is downloaded for installation or flashed.'}
