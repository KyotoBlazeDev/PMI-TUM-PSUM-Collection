"""Small UTF-8 JSON localization layer with English fallback."""

from __future__ import annotations

import json
import locale
import os
import sys
from pathlib import Path


LOCALES = Path(__file__).resolve().parent / "locales"


def _format_windows(
    value, *, time: bool, locale_name: str | None = None
) -> str | None:
    """Format using Windows NLS for a named locale or the current user."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class SYSTEMTIME(ctypes.Structure):
            _fields_ = [
                ("wYear", wintypes.WORD),
                ("wMonth", wintypes.WORD),
                ("wDayOfWeek", wintypes.WORD),
                ("wDay", wintypes.WORD),
                ("wHour", wintypes.WORD),
                ("wMinute", wintypes.WORD),
                ("wSecond", wintypes.WORD),
                ("wMilliseconds", wintypes.WORD),
            ]

        stamp = SYSTEMTIME(
            value.year,
            value.month,
            value.weekday(),
            value.day,
            value.hour,
            value.minute,
            value.second,
            value.microsecond // 1000,
        )
        buffer = ctypes.create_unicode_buffer(128)
        common_argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.POINTER(SYSTEMTIME),
            wintypes.LPCWSTR,
            wintypes.LPWSTR,
            ctypes.c_int,
        ]
        formatter = (
            ctypes.windll.kernel32.GetTimeFormatEx
            if time
            else ctypes.windll.kernel32.GetDateFormatEx
        )
        formatter.argtypes = common_argtypes if time else common_argtypes + [wintypes.LPCWSTR]
        formatter.restype = ctypes.c_int
        # A null locale name selects LOCALE_NAME_USER_DEFAULT. A null format
        # selects that locale's time or short-date pattern. For an explicit
        # locale, suppress this Windows account's custom regional overrides;
        # otherwise they can unexpectedly replace the requested locale style.
        flags = 0 if locale_name is None else 0x80000000  # LOCALE_NOUSEROVERRIDE
        arguments = [
            locale_name, flags, ctypes.byref(stamp), None, buffer, len(buffer)
        ]
        if not time:
            arguments.append(None)  # default calendar
        result = formatter(*arguments)
        return buffer.value if result else None
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def normalize_language(value: str | None) -> str:
    text = (value or "en").replace("_", "-").casefold()
    return text.split("-", 1)[0] or "en"


def detect_locale() -> str:
    """Return a normalized language-region tag for regional formatting."""
    # UI language and regional conventions are independent Windows settings.
    # PSUM_LANGUAGE therefore must not silently change date or clock formats.
    override = os.environ.get("PSUM_LOCALE")
    if override:
        return override.replace("_", "-")
    language, _encoding = locale.getlocale()
    return (language or "en").replace("_", "-")


def detect_language() -> str:
    override = os.environ.get("PSUM_LANGUAGE")
    if override:
        return normalize_language(override)
    return normalize_language(detect_locale())


def format_date(value, locale_name: str | None = None) -> str:
    requested_locale = locale_name or os.environ.get("PSUM_LOCALE")
    formatted = _format_windows(value, time=False, locale_name=requested_locale)
    if formatted:
        return formatted
    tag = (requested_locale or detect_locale()).casefold()
    if tag.endswith("-in"):
        return value.strftime("%d-%b-%y")
    if tag.startswith("id"):
        return value.strftime("%d/%m/%Y")
    return value.strftime("%d %b %Y")


def format_time(value, locale_name: str | None = None) -> str:
    requested_locale = locale_name or os.environ.get("PSUM_LOCALE")
    formatted = _format_windows(value, time=True, locale_name=requested_locale)
    if formatted:
        return formatted
    tag = (requested_locale or detect_locale()).casefold()
    pattern = "%H.%M.%S" if tag.startswith("id") else "%H:%M:%S"
    return value.strftime(pattern)


def format_datetime(value, locale_name: str | None = None) -> str:
    return f"{format_date(value, locale_name)} {format_time(value, locale_name)}"


def load_catalog(language: str | None = None) -> dict[str, str]:
    code = normalize_language(language or detect_language())
    path = LOCALES / f"{code}.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return {
        str(key): str(value)
        for key, value in data.items()
        if not str(key).startswith("_") and isinstance(value, str) and value
    }


_catalog = load_catalog()


def tr(message: str, **values) -> str:
    translated = _catalog.get(message, message)
    return translated.format(**values) if values else translated
