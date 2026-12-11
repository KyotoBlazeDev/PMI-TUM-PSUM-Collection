"""Source-preserving presentation and original-script diagnostics."""
from datetime import datetime, timezone
import math
from statistics import mean

from .models import number


def snapshot_age(taken, now=None):
    now = now or datetime.now(timezone.utc)
    try:
        stamp = datetime.fromisoformat(taken)
        if stamp.tzinfo is None:
            return {'state':'UNKNOWN','age_hours':None}
        hours = (now-stamp).total_seconds()/3600
        if hours < 0:
            return {'state':'UNKNOWN','age_hours':None}
        return {'state':'STALE' if hours > 12 else 'RECENT', 'age_hours':round(hours,2)}
    except (TypeError,ValueError):
        return {'state':'UNKNOWN','age_hours':None}


def battery_details(b):
    """Keep provider units intact, including values not safely normalizable."""
    raw = b.raw
    if b.source == 'root/Lenovo:Lenovo_Battery':
        names = ('BatteryHealth','Condition','FRUPartNumber','BarCode','DeviceChemistry',
                 'FirmwareVersion','ManufactureDate','FirstUseDate','DesignVoltage',
                 'Voltage','Wattage','Adapter','ChargeCompletionTime')
        result = {name:raw.get(name) for name in names}
        if result['FirmwareVersion'] is None:
            result['FirmwareVersion'] = raw.get('Firmware')
        return result
    if b.source == 'root/wmi:ACPI':
        static,status = raw.get('static',{}),raw.get('status',{})
        return {**{k:static.get(k) for k in ('DeviceName','ManufactureName','SerialNumber','Chemistry','DesignedVoltage','DefaultAlert1','DefaultAlert2')},
                **{k:status.get(k) for k in ('Voltage','ChargeRate','DischargeRate','PowerOnline','Charging','Discharging','Critical')}}
    result = {key:raw.get(key) for key in ('DesignVoltage','Chemistry','EstimatedRunTime','BatteryStatus')}
    states = {1:'Discharging',2:'AC available; not necessarily charging',3:'Fully charged',4:'Low charge',5:'Critical charge',6:'Charging',7:'Charging and high',8:'Charging and low',9:'Charging and critical',10:'Undefined',11:'Partially charged'}
    result['BatteryStatus meaning'] = states.get(number(raw.get('BatteryStatus')),'Unknown')
    result['DesignVoltage units'] = 'mV (Win32_Battery); design value, not a live pack voltage'
    return result


def threshold_diagnostics(snapshot):
    profiles = []
    names = ('ChargeStartControl','ChargeStartPercentage','ChargeStopControl','ChargeStopPercentage')
    for row in snapshot.data.get('registry',[]):
        values = row.get('values',{})
        if not any(n in values for n in names):
            continue
        enabled = any(values.get(n) == 1 for n in ('ChargeStartControl','ChargeStopControl'))
        profiles.append({'path':row['path'],'state':'Enabled flag cached' if enabled else 'Stored values; no enabled flag',
                         **{name:values.get(name) for name in names},'freshness':'Unknown; not proof of current thresholds or enforcement'})
    provider = snapshot.providers.get('bios_settings',{})
    return {'BIOS WMI query':provider.get('status','Not queried'),
            'BIOS WMI reason':provider.get('reason'),
            'Lenovo ACPI/power devices':snapshot.data.get('power_devices',[]),
            'ACPI device query':snapshot.providers.get('power_devices',{}),
            'Cached threshold profiles':profiles,
            'Interpretation':'BIOS WMI unavailability does not establish that Vantage lacks charge thresholds. Cached profiles and device presence are support signals only.'}


def trend_summary(history, key):
    points = []
    for row in history:
        if row.get('key') != key:
            continue
        value = number(row.get('health'))
        try:
            stamp = datetime.fromisoformat(row['time'])
            if stamp.tzinfo is None or value is None or not 0 <= value <= 150:
                continue
            points.append((stamp,value))
        except (TypeError,ValueError,KeyError):
            continue
    points.sort()
    result = {'observations':len(points),'span_days':0,'current_health_percent':points[-1][1] if points else None,
              'fit_quality':'Insufficient history','loss_percentage_points_per_month':None,'r_squared':None,
              'projected_days_to_80_percent':None,'upward_jump_observed':False,
              'note':'Linear model of reported capacity, not remaining physical life. Only the selected battery identity is used.'}
    if len(points) < 2:
        return result
    span = (points[-1][0]-points[0][0]).total_seconds()/86400
    result['span_days'] = round(span,2)
    result['upward_jump_observed'] = any(b[1]-a[1] >= 5 for a,b in zip(points,points[1:]))
    if span < 3:
        result['fit_quality'] = 'Early observations; at least 3 days required for a rate'
        return result
    xs = [(p[0]-points[0][0]).total_seconds()/86400 for p in points]
    ys = [p[1] for p in points]
    mx,my = mean(xs),mean(ys)
    denominator = sum((x-mx)**2 for x in xs)
    if denominator <= 0:
        return result
    slope = sum((x-mx)*(y-my) for x,y in zip(xs,ys))/denominator
    residual = sum((y-(my+slope*(x-mx)))**2 for x,y in zip(xs,ys))
    total = sum((y-my)**2 for y in ys)
    r2 = max(0,min(1,1-residual/total)) if total > 1e-10 else 1.0
    result['r_squared'] = round(r2,3)
    result['loss_percentage_points_per_month'] = round(-slope*30.44,3)
    enough = len(points) >= 5 and span >= 14
    result['fit_quality'] = ('Strong linear fit' if r2 >= .85 else 'Moderate linear fit' if r2 >= .5 else 'Scattered readings') if enough else 'Limited history; projection withheld (need 5 observations / 14 days)'
    if enough and r2 >= .5 and slope < -1e-10 and ys[-1] > 80 and not result['upward_jump_observed']:
        days = (ys[-1]-80)/-slope
        if math.isfinite(days):
            result['projected_days_to_80_percent'] = round(days)
    if result['upward_jump_observed']:
        result['note'] += ' An upward jump can reflect re-learning, telemetry, or replacement; history is preserved and projection withheld.'
    return result
