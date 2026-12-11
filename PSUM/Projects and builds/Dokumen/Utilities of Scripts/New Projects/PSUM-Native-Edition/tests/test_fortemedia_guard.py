from pathlib import Path

import pytest

from psum import fortemedia_guard


def test_bundled_guard_script_exists():
    assert fortemedia_guard.GUARD_SCRIPT.is_file()
    text = fortemedia_guard.GUARD_SCRIPT.read_text(encoding="utf-8")
    assert "[ValidateSet('Enforce', 'Install', 'Uninstall', 'Status')]" in text
    assert "KyotoBlazeDev-FortemediaGuard" in text
    assert "$differences = @(Compare-Object" in text
    assert "Set-GuardDirectoryAcl" in text
    assert "(A;OICI;GRGX;;;BU)" in text
    assert "(A;OICI;RX;;;BU)" not in text
    assert "Set-Acl" not in text
    assert ".SetAccessControl($acl)" in text


def test_bundled_guard_script_matches_pinned_hash():
    fortemedia_guard._verify_guard_script()


def test_modified_guard_script_is_rejected(monkeypatch):
    class ModifiedScript:
        def is_file(self):
            return True

        def read_bytes(self):
            return b"Write-Host compromised"

    monkeypatch.setattr(fortemedia_guard, "GUARD_SCRIPT", ModifiedScript())
    with pytest.raises(RuntimeError, match="SHA-256 integrity"):
        fortemedia_guard._verify_guard_script()


def test_elevated_hashing_does_not_depend_on_get_file_hash():
    source = Path(fortemedia_guard.__file__).read_text(encoding="utf-8")
    assert "Get-FileHash" not in source
    assert "[Security.Cryptography.SHA256]::Create()" in source
    assert "Set-Acl" not in source
    assert ".SetAccessControl($acl)" in source


def test_elevated_runner_rejects_enforce_from_gui():
    with pytest.raises(ValueError):
        fortemedia_guard.run_guard_elevated("Enforce")


def test_powershell_literal_escapes_apostrophes():
    assert fortemedia_guard._powershell_literal("C:\\User's\\guard.ps1") == "'C:\\User''s\\guard.ps1'"


def test_guard_is_installed_only_when_both_tasks_exist():
    installed = "Installed : True\nInstalled : True\n"
    partial = "Installed : True\nInstalled : False\n"
    assert fortemedia_guard.guard_installed(installed) is True
    assert fortemedia_guard.guard_installed(partial) is False
    assert fortemedia_guard.guard_installed("Installed : True\n") is False


def test_status_reports_missing_bundled_script(monkeypatch):
    monkeypatch.setattr(fortemedia_guard, "GUARD_SCRIPT", Path("missing-guard-script.ps1"))
    with pytest.raises(RuntimeError, match="missing"):
        fortemedia_guard.guard_status()
