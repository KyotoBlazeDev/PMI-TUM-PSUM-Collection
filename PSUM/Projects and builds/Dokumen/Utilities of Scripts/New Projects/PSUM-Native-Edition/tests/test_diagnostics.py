from pathlib import Path
import subprocess

import pytest

from psum.diagnostics import DiagnosticReportError, generate_report, is_running_as_admin


def test_powercfg_failure_becomes_user_facing_error(monkeypatch):
    def fail(*_args, **_kwargs):
        raise subprocess.CalledProcessError(
            1,
            ["powercfg"],
            output="This command requires administrator privileges.",
        )

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(DiagnosticReportError, match="administrator privileges"):
        generate_report("energy", Path("reports") / "energy.html")


def test_admin_detection_handles_unsupported_platform(monkeypatch):
    monkeypatch.delattr("psum.diagnostics.ctypes.windll", raising=False)
    assert is_running_as_admin() is False


def test_energy_report_uses_documented_sixty_second_duration(monkeypatch):
    captured = {}

    def succeed(command, **_kwargs):
        captured["command"] = command

    monkeypatch.setattr(subprocess, "run", succeed)
    generate_report("energy", Path("reports") / "energy.html")
    assert captured["command"][-2:] == ["/duration", "60"]


@pytest.mark.parametrize("kind", ["", "energy; whoami", "ENERGY"])
def test_report_kind_is_allowlisted(kind):
    with pytest.raises(ValueError, match="Unsupported diagnostic report kind"):
        generate_report(kind, Path("reports") / "report.html")


@pytest.mark.parametrize("duration", [0, 301, "60", True])
def test_energy_duration_is_validated(duration):
    with pytest.raises((TypeError, ValueError), match="energy_duration"):
        generate_report("energy", Path("reports") / "energy.html", energy_duration=duration)


def test_report_output_extension_is_allowlisted():
    with pytest.raises(ValueError, match=r"\.html or \.xml"):
        generate_report("battery", Path("reports") / "report.ps1")
