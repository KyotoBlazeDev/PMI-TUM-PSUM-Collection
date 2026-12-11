from datetime import datetime

from psum.ui import report


def test_fmt_uses_localized_datetime_formatter(monkeypatch):
    value = datetime(2026, 9, 17, 14, 5, 9)
    monkeypatch.setattr(report, "format_datetime", lambda _value: "17/09/2026 14.05.09")

    assert report.fmt(value) == "17/09/2026 14.05.09"
