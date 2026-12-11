"""Read the original PSUM trend CSV without migrating or rewriting its records."""
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile

from .models import number, count


def original_directory():
    candidate = Path(os.environ.get('LOCALAPPDATA',Path.home()/'AppData'/'Local'))/'LenovoUtility'
    # Restricted launchers may redirect LOCALAPPDATA; prefer an existing original
    # file in the actual user profile over an empty redirected directory.
    profile = Path.home()/'AppData'/'Local'/'LenovoUtility'
    return candidate if (candidate/'battery_trend.csv').is_file() else profile if (profile/'battery_trend.csv').is_file() else candidate


def parse_interval(text):
    match = re.fullmatch(r'(?:(\d+)\.)?(\d+):(\d{2}):(\d{2})',str(text or '').strip())
    if not match:
        return None
    days,hours,minutes,seconds = (int(v or 0) for v in match.groups())
    value = days*86400+hours*3600+minutes*60+seconds
    return value if minutes < 60 and seconds < 60 and value > 0 else None


def saved_interval(directory=None):
    path = (Path(directory) if directory else original_directory())/'config.json'
    try:
        return parse_interval(json.loads(path.read_text(encoding='utf-8-sig')).get('TrendLogInterval'))
    except (OSError,ValueError,TypeError,AttributeError):
        return None


def save_interval(seconds,directory=None):
    if not isinstance(seconds,int) or seconds < 60:
        raise ValueError('Recording interval must be at least 60 seconds.')
    directory = Path(directory) if directory else original_directory()
    path = directory/'config.json'
    # Preserve unrelated original settings; never replace a corrupt config silently.
    config = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
    if not isinstance(config,dict):
        raise ValueError('Original config must contain a JSON object.')
    h,remainder = divmod(seconds,3600)
    m,s = divmod(remainder,60)
    config['TrendLogInterval'] = f'{h:02}:{m:02}:{s:02}'
    directory.mkdir(parents=True,exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=directory,delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(config,stream,indent=2,ensure_ascii=False)
        os.replace(temporary,path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def timestamp(text):
    value = str(text or '').strip()
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        parsed = datetime.strptime(value,'%Y-%m-%d %H.%M.%S')
    # Original CSV uses local wall time with no offset. Preserve the source text.
    return parsed.astimezone() if parsed.tzinfo is None else parsed


def read_original(directory=None):
    directory = Path(directory) if directory else original_directory()
    path = directory/'battery_trend.csv'
    result = {'path':str(path),'interval_seconds':saved_interval(directory),'groups':{},'errors':[],'status':'Not found'}
    try:
        with path.open(encoding='utf-8-sig',newline='') as stream:
            reader = csv.DictReader(stream)
            required = {'Timestamp','BatteryIndex','FullCharge','DesignCapacity','HealthPct'}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError('Original trend CSV is missing required headers.')
            for line,raw in enumerate(reader,2):
                try:
                    index = count(raw.get('BatteryIndex'))
                    if index is None:
                        raise ValueError('Invalid BatteryIndex')
                    stamp = timestamp(raw['Timestamp'])
                    key = f'original-index:{index}'
                    row = {'key':key,'time':stamp.isoformat(),'original_time':raw['Timestamp'],
                           'full':number(raw['FullCharge']),'design':number(raw['DesignCapacity']),
                           'health':number(raw['HealthPct']),'cycles':count(raw.get('CycleCount')),
                           'event':raw.get('Event') or '', 'battery_id':raw.get('BatteryID'),
                           'manufacturer':raw.get('Manufacturer'),'source':str(path),'raw':raw}
                    if row['health'] is None or not 0 <= row['health'] <= 150:
                        raise ValueError('Invalid HealthPct')
                    result['groups'].setdefault(key,[]).append(row)
                except (ValueError,TypeError,KeyError) as exc:
                    result['errors'].append(f'Row {line}: {exc}')
        for rows in result['groups'].values():
            rows.sort(key=lambda row:row['time'])
        result['status'] = 'Available'
    except FileNotFoundError:
        pass
    except (OSError,ValueError,csv.Error,UnicodeError) as exc:
        result.update(status='Unavailable',errors=[str(exc)])
    return result


def analysis_segment(rows):
    """Validate original change events by cycle/design discontinuity.

    Keep the replacement observation itself: excluding it caused the original
    screen's erroneous zero-day / one-entry span in the user's example.
    """
    last = 0
    ignored = []
    for index,row in enumerate(rows[1:],1):
        if row.get('event') != 'Battery changed':
            continue
        prev = rows[index-1]
        pc,cc = prev.get('cycles'),row.get('cycles')
        pd,cd = prev.get('design'),row.get('design')
        replacement = (pc is not None and cc is not None and (cc < pc-20 or (pc > 20 and cc <= 5)))
        replacement = replacement or (pd is not None and pd > 0 and cd is not None and abs(cd-pd)/pd > .05)
        if replacement:
            last = index
        else:
            ignored.append(row['original_time'])
    return rows[last:], {'Battery change detected':rows[last]['original_time'] if last else None,
                        'Manufacturer at change (reported)':rows[last].get('manufacturer') if last else None,
                        'Ignored legacy change events':ignored,
                        'History grouping':'Original BatteryIndex; not automatically linked to the current battery identity.'}
