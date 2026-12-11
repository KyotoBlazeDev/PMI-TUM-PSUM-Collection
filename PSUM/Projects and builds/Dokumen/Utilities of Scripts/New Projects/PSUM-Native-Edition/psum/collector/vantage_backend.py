"""Read-only CIM queries and Lenovo's documented check-only update command."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys


QUERIES = {
    "system": "Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model,TotalPhysicalMemory",
    "processor": "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors",
    "bios": "Get-CimInstance Win32_BIOS | Select-Object SMBIOSBIOSVersion,ReleaseDate",
    "battery": "Get-CimInstance Win32_Battery | Select-Object Name,EstimatedChargeRemaining,BatteryStatus,EstimatedRunTime",
    "bios_settings": "Get-CimInstance -Namespace root/WMI -ClassName Lenovo_BiosSetting | Select-Object CurrentSetting",
}


def query(name):
    return powershell_json(QUERIES[name])


def powershell_json(expression):
    if sys.platform != "win32":
        raise RuntimeError("Hardware information requires Windows.")
    script = (
        "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; "
        "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new(); try { @("
        + expression
        + ") | ConvertTo-Json -Depth 4 -Compress } catch { "
        "[Console]::Error.WriteLine($_.Exception.Message); exit 1 }"
    )
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    executable = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [str(executable), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True, encoding="utf-8", errors="replace", timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "The hardware provider could not be queried.")
    data = json.loads(result.stdout.lstrip("\ufeff").strip() or "[]")
    return data if isinstance(data, list) else [data]


def snapshot():
    result = {}
    for name in QUERIES:
        try:
            result[name] = {"available": True, "items": query(name)}
        except (OSError, subprocess.SubprocessError, ValueError, RuntimeError) as exc:
            result[name] = {"available": False, "items": [], "error": str(exc)}
    return result


def su_helper():
    return Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Lenovo/SUHelper/SUHelper.exe"


def check_updates():
    executable = su_helper()
    if not executable.is_file():
        raise RuntimeError("Install Lenovo SU Helper and the Commercial Vantage System Update add-in first. See README.md.")
    result = subprocess.run(
        [str(executable), "-autoupdate", "-scanonly"],
        capture_output=True, encoding="utf-8", errors="replace", timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    # A completed helper process is not evidence that the asynchronous scan finished.
    return {"return_code": result.returncode, "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(), "command": [str(executable), "-autoupdate", "-scanonly"]}
