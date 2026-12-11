"""Launch the bundled Fortemedia Guard PowerShell component."""

from __future__ import annotations

import subprocess
import base64
import hashlib
import re
import tempfile
from pathlib import Path


GUARD_SCRIPT = Path(__file__).resolve().parent / "scripts" / "fortemedia-guard.ps1"
GUARD_SCRIPT_SHA256 = "a14e63f06b443e553f576875f8826d223994d5fdd27f0a149bbeb003db45ca7a"
GUARD_TASK_COUNT = 2


def guard_status() -> str:
    if not GUARD_SCRIPT.is_file():
        raise RuntimeError(f"Bundled guard script is missing: {GUARD_SCRIPT}")
    command = (
        f"& '{str(GUARD_SCRIPT).replace(chr(39), chr(39) * 2)}' -Mode Status "
        "| Format-List | Out-String -Width 160"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True,
        text=True,
        timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    output = (result.stdout or result.stderr or "").strip()
    if result.returncode:
        raise RuntimeError(output or f"Status exited with code {result.returncode}")
    return output or "No Fortemedia status was returned."


def guard_installed(status_output: str) -> bool:
    """Return true only when both scheduled Guard tasks are installed."""
    values = re.findall(r"^Installed\s*:\s*(True|False)\s*$", status_output, re.MULTILINE)
    return len(values) == GUARD_TASK_COUNT and all(value == "True" for value in values)


def _powershell_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _verify_guard_script() -> None:
    if not GUARD_SCRIPT.is_file():
        raise RuntimeError(f"Bundled guard script is missing: {GUARD_SCRIPT}")
    actual = hashlib.sha256(GUARD_SCRIPT.read_bytes()).hexdigest()
    if actual != GUARD_SCRIPT_SHA256:
        raise RuntimeError("Bundled guard script failed its SHA-256 integrity check")


def run_guard_elevated(mode: str) -> str:
    if mode not in {"Install", "Uninstall"}:
        raise ValueError("Only Install and Uninstall may be elevated")
    _verify_guard_script()
    try:
        import win32con
        import win32event
        import win32process
        from win32com.shell import shell, shellcon
    except ImportError as error:
        raise RuntimeError("pywin32 is required for administrator approval") from error
    output_file = tempfile.NamedTemporaryFile(
        prefix="psum-fortemedia-", suffix=".log", delete=False
    )
    output_path = Path(output_file.name)
    output_file.close()
    command = f"""
$ErrorActionPreference = 'Stop'
$exitCode = 0
$text = ''
try {{
    $source = {_powershell_literal(str(GUARD_SCRIPT))}
    $expectedHash = '{GUARD_SCRIPT_SHA256.upper()}'

    function Get-Sha256([string] $Path) {{
        $stream = [IO.File]::OpenRead($Path)
        try {{
            $sha256 = [Security.Cryptography.SHA256]::Create()
            try {{
                return ([BitConverter]::ToString($sha256.ComputeHash($stream))).Replace('-', '')
            }}
            finally {{
                $sha256.Dispose()
            }}
        }}
        finally {{
            $stream.Dispose()
        }}
    }}

    if ((Get-Sha256 $source) -ne $expectedHash) {{
        throw 'Bundled guard script failed its SHA-256 integrity check after elevation.'
    }}

    $guardDirectory = Join-Path $env:ProgramData 'KyotoBlazeDev\\FortemediaGuard'
    New-Item -ItemType Directory -Path $guardDirectory -Force | Out-Null
    $acl = [Security.AccessControl.DirectorySecurity]::new()
    $acl.SetSecurityDescriptorSddlForm(
        'O:BAG:BAD:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;GRGX;;;BU)'
    )
    ([IO.DirectoryInfo]::new($guardDirectory)).SetAccessControl($acl)

    $bootstrap = Join-Path $guardDirectory 'verified-bootstrap.ps1'
    Copy-Item -LiteralPath $source -Destination $bootstrap -Force
    ([IO.DirectoryInfo]::new($guardDirectory)).SetAccessControl($acl)
    if ((Get-Sha256 $bootstrap) -ne $expectedHash) {{
        throw 'Protected guard copy failed its SHA-256 integrity check.'
    }}
    try {{
        $text = (& $bootstrap -Mode {mode} 2>&1 | Out-String -Width 160)
    }}
    finally {{
        Remove-Item -LiteralPath $bootstrap -Force -ErrorAction SilentlyContinue
    }}
}}
catch {{
    $exitCode = 1
    $text = ($_ | Format-List * -Force | Out-String -Width 160)
}}
[IO.File]::WriteAllText({_powershell_literal(str(output_path))}, $text, [Text.Encoding]::UTF8)
exit $exitCode
"""
    encoded = base64.b64encode(command.encode("utf-16-le")).decode("ascii")
    try:
        process = shell.ShellExecuteEx(
            fMask=shellcon.SEE_MASK_NOCLOSEPROCESS,
            lpVerb="runas",
            lpFile="powershell.exe",
            lpParameters=f"-NoLogo -NoProfile -ExecutionPolicy Bypass -EncodedCommand {encoded}",
            nShow=win32con.SW_SHOWNORMAL,
        )["hProcess"]
        win32event.WaitForSingleObject(process, win32event.INFINITE)
        code = int(win32process.GetExitCodeProcess(process))
        output = output_path.read_text(encoding="utf-8-sig", errors="replace").strip()
        if code:
            raise RuntimeError(output or f"PowerShell exited with code {code}")
        return output or f"{mode} completed successfully."
    finally:
        try:
            output_path.unlink(missing_ok=True)
        except OSError:
            pass
