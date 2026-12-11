"""Battery normalization inherited from PSUM Remake Python."""
import hashlib
import re

from .models import Battery, capacity, count, cycles, number, temperature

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



