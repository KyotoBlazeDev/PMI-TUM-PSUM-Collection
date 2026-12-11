from psum.analysis.polling import LivePollCadence
from psum.collector import windows_wmi


def test_normal_and_minimized_cadence():
    cadence = LivePollCadence()
    cadence.completed(True)
    assert cadence.delay_ms() == 10_000
    assert cadence.delay_ms(minimized=True) == 30_000


def test_unavailable_provider_backs_off_and_recovers():
    cadence = LivePollCadence()
    for expected in (20_000, 40_000, 60_000, 60_000):
        cadence.completed(False)
        assert cadence.delay_ms() == expected
    cadence.completed(True)
    assert cadence.delay_ms() == 10_000
    assert cadence.delay_ms(minimized=True) == 30_000


def test_minimizing_does_not_shorten_failure_backoff():
    cadence = LivePollCadence()
    cadence.completed(False)
    assert cadence.delay_ms(minimized=True) == 30_000
    cadence.completed(False)
    assert cadence.delay_ms(minimized=True) == 40_000


def test_live_poll_queries_only_dynamic_battery_classes(monkeypatch):
    calls = []
    monkeypatch.setattr(windows_wmi, "connect_wmi", lambda namespace: namespace)

    def query(namespace, class_name):
        calls.append((namespace, class_name))
        return [{"class": class_name}]

    monkeypatch.setattr(windows_wmi, "query_class", query)
    result = windows_wmi.collect_windows_live_raw_all()
    assert calls == [(r"root\WMI", "BatteryStatus"), (r"root\cimv2", "Win32_Battery")]
    assert set(result) == {"BatteryStatus", "Win32_Battery"}
