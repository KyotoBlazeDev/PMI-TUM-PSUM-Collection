"""Native COM/WMI collection. No PowerShell, shell commands, or firmware writes on collection."""
import hashlib
import os
import re
from .models import Snapshot, Battery, number, capacity, temperature, count, cycles

QUERIES = {
    'system': ('root/cimv2', 'Win32_ComputerSystem'),
    'product': ('root/cimv2', 'Win32_ComputerSystemProduct'),
    'bios': ('root/cimv2', 'Win32_BIOS'),
    'os': ('root/cimv2', 'Win32_OperatingSystem'),
    'memory': ('root/cimv2', 'Win32_PhysicalMemory'),
    'win_battery': ('root/cimv2', 'Win32_Battery'),
    'static': ('root/wmi', 'BatteryStaticData'),
    'full': ('root/wmi', 'BatteryFullChargedCapacity'),
    'status': ('root/wmi', 'BatteryStatus'),
    'cycle': ('root/wmi', 'BatteryCycleCount'),
    'lenovo_battery': ('root/Lenovo', 'Lenovo_Battery'),
    'odometer': ('root/Lenovo', 'Lenovo_Odometer'),
    'warranty': ('root/Lenovo', 'Lenovo_WarrantyElement'),
    'warranty_info': ('root/Lenovo', 'Lenovo_WarrantyInformation'),
    'bios_settings': ('root/wmi', 'Lenovo_BiosSetting'),
    'services': ('root/cimv2', 'Win32_Service'),
    'power_devices': ('root/cimv2', 'Win32_PnPEntity'),
}


def plain(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (tuple, list)):
        return [plain(v) for v in value]
    return str(value)


class Wmi:
    def __init__(self):
        self.connections = {}
        import win32com.client
        self.locator = win32com.client.Dispatch('WbemScripting.SWbemLocator')

    def connection(self, namespace):
        if namespace not in self.connections:
            service = self.locator.ConnectServer('.', namespace.replace('/', '\\'))
            service.Security_.ImpersonationLevel = 3
            self.connections[namespace] = service
        return self.connections[namespace]

    def query(self, namespace, classname):
        service = self.connection(namespace)
        # ReturnImmediately + ForwardOnly; the GUI process bounds the entire job.
        query = 'SELECT * FROM '+classname
        if classname == 'Win32_PnPEntity':
            query += " WHERE Name LIKE 'Lenovo%' AND (Name LIKE '%ACPI%' OR Name LIKE '%Power%')"
        result = service.ExecQuery(query, 'WQL', 48)
        rows = []
        for obj in result:
            rows.append({p.Name: plain(p.Value) for p in obj.Properties_})
        return rows


def fingerprint(*values):
    return hashlib.sha256('|'.join(str(v) for v in values).encode()).hexdigest()[:20]


def normalize(data):
    result = []
    for i, row in enumerate(data.get('lenovo_battery', [])):
        identity = row.get('BatteryID') or row.get('DeviceID') or row.get('SerialNumber')
        key = fingerprint('Lenovo', identity or f'index:{i}', row.get('SerialNumber'), row.get('DesignCapacity'), row.get('Manufacturer'))
        p = number(row.get('RemainingPercentage', row.get('ChargeRemaining', row.get('EstimatedChargeRemaining'))))
        name = f'Battery {identity}' if str(identity).isdigit() else str(identity or f'Battery {i}')
        result.append(Battery(key, 'root/Lenovo:Lenovo_Battery', name, str(row.get('Manufacturer') or 'Unknown'), capacity(row.get('DesignCapacity')), capacity(row.get('FullChargeCapacity')), capacity(row.get('RemainingCapacity')), p if p is not None and 0 <= p <= 100 else None, count(row.get('CycleCount')), temperature(row.get('Temperature')), number(row.get('Voltage')), str(row.get('Status') or 'Unknown'), row))
    # Match the original: a returned Lenovo record remains the selected source,
    # even when one of its capacity fields is unavailable.
    if result:
        odo = data.get('odometer',[])
        cycle_map = cycles(odo[0].get('Battery_cycles')) if odo else {}
        for battery in result:
            # Bind an odometer count only through an explicit Lenovo battery index.
            match = re.fullmatch(r'Battery\s*(\d+)',battery.name,re.I)
            if battery.cycles is None and match:
                battery.cycles = cycle_map.get(int(match[1]))
        return result
    # ACPI instances are joined only on exact InstanceName, never enumeration order.
    groups = {}
    for category in ('static', 'full', 'status', 'cycle'):
        for row in data.get(category, []):
            identity = row.get('InstanceName')
            if identity:
                groups.setdefault(identity, {})[category] = row
    acpi = []
    for identity, group in groups.items():
        static, full, status, cyc = (group.get(k, {}) for k in ('static', 'full', 'status', 'cycle'))
        relative = bool((count(static.get('Capabilities')) or 0) & 0x40000000)
        dc = None if relative else capacity(static.get('DesignedCapacity', static.get('DesignCapacity')))
        fc = None if relative else capacity(full.get('FullChargedCapacity'))
        rem = None if relative else capacity(status.get('RemainingCapacity'))
        charge = rem/fc*100 if rem is not None and fc is not None and fc > 0 and rem <= fc else None
        raw = {k: v for k,v in group.items()}
        acpi.append(Battery(fingerprint('ACPI', identity, static.get('SerialNumber')), 'root/wmi:ACPI', str(static.get('DeviceName') or identity), str(static.get('ManufactureName') or 'Unknown'), dc, fc, rem, charge, count(cyc.get('CycleCount')), None, number(status.get('Voltage')), 'Charging' if status.get('Charging') else 'Discharging' if status.get('Discharging') else 'OK' if status else 'Unknown', raw))
    if acpi:
        return acpi
    if result:
        return result
    for i, row in enumerate(data.get('win_battery', [])):
        dc,fc = capacity(row.get('DesignCapacity')),capacity(row.get('FullChargeCapacity'))
        charge = number(row.get('EstimatedChargeRemaining'))
        # Microsoft documents zero as unsupported for these Win32 capacities.
        result.append(Battery(fingerprint('Win32', row.get('DeviceID') or i), 'root/cimv2:Win32_Battery', str(row.get('Name') or 'Battery'),
                              design=dc if dc and dc > 0 else None,full=fc if fc and fc > 0 else None,
                              charge=charge if charge is not None and 0 <= charge <= 100 else None,
                              status=str(row.get('Status') or 'Unknown'),raw=row))
    return result


def registry_status():
    import winreg
    paths = [r'SOFTWARE\Lenovo\PWRMGRV\Data', r'SOFTWARE\WOW6432Node\Lenovo\PWRMGRV\Data', r'SOFTWARE\Lenovo\SystemInterfaceFoundation', r'SOFTWARE\Lenovo\Commercial Vantage']
    rows = []
    # Original Get-ChargeThresholdDiagnostics also reads per-pack ConfKeys.
    for base in (r'SOFTWARE\Lenovo\PWRMGRV\ConfKeys\Data',r'SOFTWARE\WOW6432Node\Lenovo\PWRMGRV\ConfKeys\Data'):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,base) as parent:
                paths.extend(base+'\\'+winreg.EnumKey(parent,i) for i in range(winreg.QueryInfoKey(parent)[0]))
        except OSError as exc:
            if getattr(exc,'winerror',None) not in (2,3):
                rows.append({'path':'HKLM\\'+base,'status':'Unavailable','reason':str(exc)})
    for hive, label in [(winreg.HKEY_LOCAL_MACHINE, 'HKLM'), (winreg.HKEY_CURRENT_USER, 'HKCU')]:
        for path in paths:
            try:
                with winreg.OpenKey(hive, path) as key:
                    values = {}
                    for i in range(winreg.QueryInfoKey(key)[1]):
                        name, value, _ = winreg.EnumValue(key, i)
                        values[name] = plain(value)
                    rows.append({'path': label+'\\'+path, 'values': values, 'provenance': 'Registry cache; age and current hardware enforcement unknown'})
            except OSError as exc:
                if getattr(exc,'winerror',None) not in (2,3):
                    rows.append({'path':label+'\\'+path,'status':'Unavailable','reason':str(exc)})
                continue
    return rows


def collect(progress=lambda text: None):
    snap = Snapshot()
    if os.name != 'nt':
        snap.errors.append({'source': 'Windows', 'message': 'Native collection requires Windows.'})
        return snap
    import pythoncom
    pythoncom.CoInitialize()
    try:
        wmi = Wmi()
        for key, (ns, cls) in QUERIES.items():
            progress(f'Reading {ns}: {cls}')
            try:
                rows = wmi.query(ns, cls)
                if key == 'services':
                    rows = [r for r in rows if any(t in str(r.get('Name', '')).lower() for t in ('lenovo', 'imcontroller', 'vantage'))]
                snap.data[key] = rows
                snap.providers[key] = {'source': ns+':'+cls, 'status': 'Available' if rows else 'No records', 'count': len(rows)}
            except Exception as exc:
                error = str(exc)
                snap.data[key] = []
                snap.providers[key] = {'source': ns+':'+cls, 'status': 'Unavailable', 'reason': error}
                snap.errors.append({'source': ns+':'+cls, 'message': error})
        snap.data['registry'] = registry_status()
        snap.batteries = normalize(snap.data)
        return snap
    finally:
        if 'wmi' in locals():
            wmi.connections.clear()
            del wmi
        import gc
        gc.collect()  # release COM objects retained by exception tracebacks before COM teardown
        pythoncom.CoUninitialize()


def demo_snapshot():
    s = Snapshot(demo=True)
    s.batteries = [Battery('DEMO-BATTERY', 'Simulated fixture', 'Demo battery', 'Example manufacturer', 50000, 41000, 28700, 70, 285, 29, 11700, 'Discharging')]
    s.data = {'system': [{'Manufacturer': 'SIMULATED', 'Model': 'PSUM demonstration'}], 'bios': [{'SMBIOSBIOSVersion': 'DEMO (1.20)', 'ReleaseDate': '20260101000000.000000+000'}], 'product': [{'Name': 'DEMO0000'}], 'memory': [{'Capacity': 8589934592, 'ConfiguredClockSpeed': 3200}, {'Capacity': 8589934592, 'ConfiguredClockSpeed': 3200}], 'odometer': [{'CPU_uptime': 3600000, 'Shock_events': 12, 'Thermal_events': 3}], 'bios_settings': [{'CurrentSetting': 'BatteryChargeThresholdStart,40'}, {'CurrentSetting': 'BatteryChargeThresholdStop,80'}]}
    s.providers = {key: {'status': 'Simulated', 'source': 'Demo fixture'} for key in s.data}
    return s
