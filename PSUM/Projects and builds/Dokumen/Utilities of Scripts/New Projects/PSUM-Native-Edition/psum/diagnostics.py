"""User-triggered, read-only Windows power diagnostics."""

from pathlib import Path
import ctypes
import subprocess


REPORT_OPTIONS = {"battery": "/batteryreport", "energy": "/energy", "sleep": "/sleepstudy"}


class DiagnosticReportError(RuntimeError):
    """A user-facing powercfg failure, with command output preserved."""


def is_running_as_admin() -> bool:
    """Return whether the current Windows process has an elevated token."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def generate_report(kind: str, output: Path, *, energy_duration: int = 60) -> Path:
    if kind not in REPORT_OPTIONS:
        raise ValueError(f"Unsupported diagnostic report kind: {kind!r}")
    if isinstance(energy_duration, bool) or not isinstance(energy_duration, int):
        raise TypeError("energy_duration must be an integer number of seconds")
    if not 1 <= energy_duration <= 300:
        raise ValueError("energy_duration must be between 1 and 300 seconds")

    option = REPORT_OPTIONS[kind]
    output = Path(output)
    if output.suffix.lower() not in {".html", ".xml"}:
        raise ValueError("Diagnostic reports must use an .html or .xml filename")
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        command = ["powercfg", option, "/output", str(output)]
        if kind == "energy":
            command.extend(["/duration", str(energy_duration)])
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as error:
        details = (error.stderr or error.stdout or "").strip()
        if not details:
            details = f"powercfg exited with status {error.returncode}."
        raise DiagnosticReportError(details) from error
    return output
