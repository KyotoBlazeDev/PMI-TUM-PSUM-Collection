from psum.collector.lenovo_wmi import collect_lenovo_batteries
from psum.collector.presence import _classify_connect_error, probe_lenovo


def test_invalid_namespace_warns_about_sif():
    notes = _classify_connect_error("Invalid namespace")
    blob = " ".join(notes).lower()
    assert "root\\lenovo" in blob or "namespace" in blob
    assert "system interface foundation" in blob
    assert "vantage" in blob


def test_access_denied_asks_for_admin():
    notes = _classify_connect_error("Access is denied. 0x80041003")
    blob = " ".join(notes).lower()
    assert "access" in blob
    assert "elevated" in blob


def test_probe_without_pywin32_is_safe():
    info = probe_lenovo()
    assert info.pywin32_ok is False or isinstance(info.warnings, list)
    assert isinstance(info.warnings, list)


def test_missing_lenovo_namespace_does_not_raise(monkeypatch):
    def missing_namespace():
        raise RuntimeError("Invalid namespace")

    monkeypatch.setattr(
        "psum.collector.lenovo_wmi.connect_lenovo_wmi", missing_namespace
    )
    assert collect_lenovo_batteries() == ([], None)


def test_missing_lenovo_battery_class_does_not_raise(monkeypatch):
    class MissingBatteryClass:
        def Get(self, _class_name):
            raise RuntimeError("Invalid class")

    monkeypatch.setattr(
        "psum.collector.lenovo_wmi.connect_lenovo_wmi", lambda: MissingBatteryClass()
    )
    assert collect_lenovo_batteries() == ([], None)
