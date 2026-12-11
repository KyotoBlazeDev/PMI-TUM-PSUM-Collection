"""Read the PSUM battery providers through Windows CIM."""
import json
import os
import subprocess

from .models import Battery, Snapshot
from .normalize import normalize


QUERY = r"""
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$queries = [ordered]@{
    lenovo_battery = @('root/Lenovo', 'Lenovo_Battery')
    odometer = @('root/Lenovo', 'Lenovo_Odometer')
    static = @('root/wmi', 'BatteryStaticData')
    full = @('root/wmi', 'BatteryFullChargedCapacity')
    status = @('root/wmi', 'BatteryStatus')
    cycle = @('root/wmi', 'BatteryCycleCount')
    win_battery = @('root/cimv2', 'Win32_Battery')
}
$data = @{}
$failures = @{}
foreach ($entry in $queries.GetEnumerator()) {
    try {
        $data[$entry.Key] = @(Get-CimInstance -Namespace $entry.Value[0] -ClassName $entry.Value[1] -ErrorAction Stop |
            Select-Object -Property * -ExcludeProperty CimClass,CimInstanceProperties,CimSystemProperties)
    } catch {
        $failures[$entry.Key] = $_.Exception.Message
    }
}
@{data=$data; failures=$failures} | ConvertTo-Json -Depth 5 -Compress
"""


def collect():
    if os.name != 'nt':
        raise RuntimeError('Live battery telemetry requires Windows.')
    result = subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', QUERY],
        capture_output=True, encoding='utf-8', errors='replace', check=True,
        timeout=20, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    payload = json.loads(result.stdout)
    failures = payload['failures']
    return Snapshot(batteries=normalize(payload['data']), providers=failures, errors=list(failures))


def demo_snapshot():
    return Snapshot(demo=True, batteries=[
        Battery('demo-main', 'Simulated', 'Main battery', design=50000,
                full=41000, remaining=28700, charge=70, cycles=285,
                temp=29, voltage=11700, status='Discharging'),
        Battery('demo-aux', 'Simulated', 'Auxiliary battery', design=24000,
                full=17400, remaining=6960, charge=40, cycles=510,
                temp=34, voltage=11400, status='Charging'),
    ])
