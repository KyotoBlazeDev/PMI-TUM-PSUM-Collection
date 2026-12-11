"""Derived policies ported from the supplied original, without hardware I/O."""
from statistics import mean
from .models import number, count


def classify(b):
    h = b.health
    # Activity is not a failure state: Lenovo reports NoActivity while idle/full.
    # Unknown vendor strings must not be promoted to a replacement warning.
    failure = str(b.status).strip().casefold() in {
        'failed','failure','critical','error','degraded','pred fail','nonrecover',
        'permanent failure','battery failure','battery error','hardware error',
    }
    if failure:
        return {'label':'Critical','severity':4,'message':'The provider explicitly reports a battery fault: '+str(b.status)}
    if h is None:
        return {'label': 'Unknown', 'severity': None, 'message': 'Valid paired capacities are unavailable.'}
    c = b.cycles or 0
    if h < 20 or c > 1500:
        label, severity, message = 'Critical', 4, 'Reported battery condition requires attention; inspect and consider replacement.'
    elif h < 40 or (c > 1000 and h < 60):
        label, severity, message = 'Poor', 3, 'Consider battery replacement soon.'
    elif h < 60 or (c > 500 and h < 75):
        label, severity, message = 'Fair', 2, 'Normal aging has significantly reduced available runtime.'
    elif h < 80:
        label, severity, message = 'Warning', 1, 'Capacity health is below 80%; monitor available runtime.'
    else:
        label, severity, message = 'Good', 0, 'Reported capacity health is good.'
    return dict(label=label, severity=severity, message=message)


def thermal(t):
    if t is None:
        return 'Unavailable'
    return 'Cold Alert' if t < 15 else 'Critical' if t > 60 else 'Elevated' if t >= 51 else 'Warm' if t >= 41 else 'Cool'


def grade(score):
    return next(label for cutoff, label in [(85, 'Excellent'), (70, 'Good'), (55, 'Fair'), (35, 'Poor'), (0, 'Critical')] if score >= cutoff)


def reliability(b):
    h, c, t, p = b.health, b.cycles, b.temp, b.charge
    hf = None if h is None else (1 if h >= 90 else .85+(h-80)/10*.15 if h >= 80 else .45+(h-60)/20*.4 if h >= 60 else .15+(h-40)/20*.3 if h >= 40 else max(0, h/40*.15))
    cf = None if c is None else (1 if c <= 300 else .85-(c-300)/300*.2 if c <= 600 else .65-(c-600)/400*.35 if c <= 1000 else max(0, .3-(c-1000)/500*.3))
    tf = None if t is None else (1 if 15 <= t <= 35 else .9 if 35 < t <= 40 else .65 if 40 < t <= 50 else .3 if 50 < t <= 60 else 0 if t > 60 else .7 if t >= 5 else .4)
    pf = None if p is None else (1 if 20 <= p <= 80 else .85 if 80 < p <= 90 else .7 if p >= 10 else .4)
    parts = {name: {'score': round((.7 if fraction is None else fraction)*weight, 1), 'weight': weight, 'assumed': fraction is None} for name, fraction, weight in [('Capacity', hf, 55), ('Cycles', cf, 20), ('Temperature', tf, 15), ('Charge range', pf, 10)]}
    if h is None and c is None and t is None and p is None:
        return {'score': None, 'grade': 'Unavailable', 'components': parts}
    score = round(sum(x['score'] for x in parts.values()))
    return dict(score=score, grade=grade(score), components=parts, note='Heuristic, not a physical reliability measurement. Missing components use the original neutral 70% assumption.')


def memory_info(modules):
    speeds = {number(m.get('ConfiguredClockSpeed')) or number(m.get('Speed')) for m in modules}
    speeds.discard(None)
    return {'modules': len(modules), 'total_gb': round(sum(number(m.get('Capacity')) or 0 for m in modules)/1024**3, 2), 'speed_mismatch': len(speeds) > 1, 'speeds_mhz': sorted(speeds), 'upgradeability': 'Not inferred from WMI; consult the hardware maintenance manual.'}


def odometer(rows):
    row = rows[0] if rows else {}
    lower = {k.lower().replace('_', ''): v for k, v in row.items()}
    return {key: count(lower.get(alias)) for key, alias in [('uptime_seconds', 'cpuuptime'), ('shock_events', 'shockevents'), ('thermal_events', 'thermalevents')]}


def health_score(snapshot):
    bs = snapshot.batteries
    h = min((b.health for b in bs if b.health is not None), default=None)
    c = max((b.cycles for b in bs if b.cycles is not None), default=None)
    odo = odometer(snapshot.data.get('odometer', []))
    cdrt = any(v is not None for v in odo.values())
    wb, wc = (50, 20) if cdrt else (65, 30)
    parts = {'Battery health': {'score': round((.7 if h is None else min(h, 100)/100)*wb, 1), 'weight': wb, 'assumed': h is None}, 'Cycles': {'score': round((.7 if c is None else max(0, (1000-c)/1000))*wc, 1), 'weight': wc, 'assumed': c is None}}
    for key, weight, low, middle, divisor1, divisor2 in [('shock_events', 15, 20000, 60000, 80000, 100000), ('thermal_events', 10, 50, 200, 300, 700)]:
        if cdrt:
            v = odo[key]
            f = 0 if v is None else 1 if v <= low else 1-(v-low)/divisor1 if v <= middle else max(0, 1-(v-low)/divisor2)
            parts[key] = {'score': round(f*weight, 1), 'weight': weight, 'unavailable': v is None}
    mem = memory_info(snapshot.data.get('memory', []))
    parts['Memory'] = {'score': 0 if mem['speed_mismatch'] else 5, 'weight': 5, 'assumed': mem['modules'] == 0}
    score = max(0, min(100, round(sum(v['score'] for v in parts.values()))))
    return {'score': score if bs else None, 'grade': grade(score) if bs else 'Unavailable', 'components': parts, 'note': 'Original heuristic weights. Assumptions are flagged; no hardware certification.'}


def readiness(snapshot):
    hs = [b.health for b in snapshot.batteries if b.health is not None]
    cs = [b.cycles for b in snapshot.batteries if b.cycles is not None]
    h, c = min(hs, default=None), max(cs, default=None)
    mem = memory_info(snapshot.data.get('memory', []))
    checks = {'Battery health': {'value': h, 'status': 'WARN' if h is None else 'PASS' if h >= 80 else 'WARN' if h >= 70 else 'FAIL'}, 'Cycle count': {'value': c, 'status': 'INFO' if c is None else 'PASS' if c < 300 else 'WARN' if c < 500 else 'FAIL'}, 'Memory': {'value': mem, 'status': 'WARN' if not mem['modules'] or mem['speed_mismatch'] else 'PASS'}, 'BIOS': {'value': snapshot.data.get('bios', []), 'status': 'PASS' if snapshot.data.get('bios') else 'WARN'}}
    for key, limit in [('shock_events', 20000), ('thermal_events', 50)]:
        v = odometer(snapshot.data.get('odometer', []))[key]
        checks[key] = {'value': v, 'status': 'INFO' if v is None else 'PASS' if v <= limit else 'WARN'}
    bios = snapshot.data.get('bios',[])
    release = str(bios[0].get('ReleaseDate','')) if bios else ''
    from datetime import datetime, timezone
    try:
        date = datetime.strptime(release[:8],'%Y%m%d').replace(tzinfo=timezone.utc)
        years = max(0,(datetime.now(timezone.utc)-date).days/365.25)
        checks['BIOS release age'] = {'value':round(years,1),'status':'INFO','note':'Firmware release age is not the age of the device.'}
    except ValueError:
        checks['BIOS release age'] = {'value':None,'status':'INFO'}
    verdict = 'NOT READY' if any(v['status'] == 'FAIL' for v in checks.values()) else 'REVIEW NEEDED' if any(v['status'] == 'WARN' for v in checks.values()) else 'READY'
    return {'verdict': verdict, 'checks': checks, 'note': 'Diagnostic screening only. Missing telemetry requires review.'}


def age_estimate(b, history=()):
    methods, lower = {}, None
    if b.cycles is not None:
        methods['Cycle model (250/year)'] = b.cycles/250
    if b.health is not None:
        methods['Capacity model (4% loss/year)'] = max(0, (100-b.health)/4)
    valid = sorted((r for r in history if r.get('key') == b.key and r.get('health') is not None), key=lambda r: r['time'])
    from datetime import datetime
    span = 0
    if len(valid) >= 2:
        span = (datetime.fromisoformat(valid[-1]['time'])-datetime.fromisoformat(valid[0]['time'])).total_seconds()/86400
        drop = valid[0]['health']-valid[-1]['health']
        if span >= 7:
            if drop > 0:
                methods['Observed endpoint slope'] = max(0, (100-valid[-1]['health'])/(drop/span)/365)
            else:
                lower = span/365
    values = list(methods.values())
    estimate = mean(values) if values else None
    if 'Observed endpoint slope' in methods and span >= 90 and len(values) > 1:
        estimate = methods['Observed endpoint slope']*.5 + mean([v for k,v in methods.items() if k != 'Observed endpoint slope'])*.5
    spread = max(values)-min(values) if values else None
    confidence = 'Unknown' if not values else 'Medium' if len(values) == 1 else 'High' if spread <= 1 else 'Medium' if spread <= 2 else 'Low'
    return {'estimated_years': round(estimate, 1) if estimate is not None else None, 'method_agreement': confidence, 'methods': methods, 'observed_history_years_lower_bound': lower, 'note': 'Usage models, not manufacture date. Agreement does not establish actual age. Flat/improving history is kept as a lower bound and excluded from averaging.'}
