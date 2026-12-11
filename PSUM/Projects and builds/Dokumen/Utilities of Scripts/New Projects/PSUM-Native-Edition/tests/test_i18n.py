import json
from datetime import datetime

from psum import i18n


def test_indonesian_catalog_is_valid_and_has_metadata():
    data = json.loads((i18n.LOCALES / "id.json").read_text(encoding="utf-8"))
    assert data["_locale"] == "id"
    assert data["_language"] == "Bahasa Indonesia"
    assert data["Warranty"] == "Garansi"


def test_language_normalization_accepts_windows_locale():
    assert i18n.normalize_language("id_ID") == "id"
    assert i18n.normalize_language("id-ID") == "id"


def test_missing_catalog_and_key_fall_back_to_english():
    assert i18n.load_catalog("not-a-language") == {}
    assert i18n.tr("Untranslated test value") == "Untranslated test value"


def test_indonesian_uses_dot_separated_clock():
    value = datetime(2026, 9, 17, 14, 5, 9)
    assert i18n.format_datetime(value, "id-ID") == "17/09/2026 14.05.09"


def test_indian_region_uses_windows_short_date():
    value = datetime(2026, 9, 17, 14, 5, 9)
    expected = "17-09-2026" if i18n.sys.platform == "win32" else "17-Sep-26"
    assert i18n.format_date(value, "en-IN") == expected


def test_windows_user_format_is_preferred_when_no_override(monkeypatch):
    value = datetime(2026, 9, 17, 14, 5, 9)
    monkeypatch.delenv("PSUM_LOCALE", raising=False)
    monkeypatch.delenv("PSUM_LANGUAGE", raising=False)
    monkeypatch.setattr(
        i18n,
        "_format_windows",
        lambda _value, *, time, locale_name=None: (
            "14.05.09" if time else "17/09/2026"
        ),
    )

    assert i18n.format_datetime(value) == "17/09/2026 14.05.09"


def test_language_override_does_not_override_regional_format(monkeypatch):
    value = datetime(2026, 9, 17, 14, 5, 9)
    calls = []
    monkeypatch.setenv("PSUM_LANGUAGE", "id")
    monkeypatch.delenv("PSUM_LOCALE", raising=False)
    monkeypatch.setattr(
        i18n,
        "_format_windows",
        lambda _value, *, time, locale_name=None: calls.append(locale_name)
        or ("2:05:09 PM" if time else "9/17/2026"),
    )

    assert i18n.format_datetime(value) == "9/17/2026 2:05:09 PM"
    assert calls == [None, None]


def test_locale_override_is_passed_to_windows(monkeypatch):
    value = datetime(2026, 9, 17, 14, 5, 9)
    calls = []
    monkeypatch.setenv("PSUM_LOCALE", "de-DE")
    monkeypatch.setattr(
        i18n,
        "_format_windows",
        lambda _value, *, time, locale_name=None: calls.append(locale_name)
        or ("14:05:09" if time else "17.09.2026"),
    )

    assert i18n.format_datetime(value) == "17.09.2026 14:05:09"
    assert calls == ["de-DE", "de-DE"]
