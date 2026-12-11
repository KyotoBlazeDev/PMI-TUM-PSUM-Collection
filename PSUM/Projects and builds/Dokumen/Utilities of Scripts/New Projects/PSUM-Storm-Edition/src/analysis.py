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



