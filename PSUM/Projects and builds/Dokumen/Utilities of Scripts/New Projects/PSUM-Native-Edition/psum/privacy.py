"""Redact unique identifiers unless the user asks to see them."""

from __future__ import annotations

IDENTITY_FIELDS = frozenset(
    {
        "serial_number",
        "system_id",
        "SerialNumber",
        "Serial",
        "SerialNumberSystem",
        "IdentifyingNumber",
    }
)


def _identity_key(value: object) -> str:
    """Normalize provider-specific spelling without weakening field matching."""
    return "".join(char for char in str(value).casefold() if char.isalnum())


_NORMALIZED_IDENTITY_FIELDS = frozenset(_identity_key(key) for key in IDENTITY_FIELDS)


def mask_id(value: object | None, visible: int = 4) -> str:
    if value is None:
        return "hidden"
    text = str(value).strip()
    if not text or text.upper() in {"N/A", "NA", "NULL"}:
        return "hidden"
    if len(text) <= visible:
        return "•" * len(text)
    return "•" * (len(text) - visible) + text[-visible:]


def show_id(value: object | None, reveal: bool) -> str:
    if value is None or str(value).strip() == "":
        return "N/A"
    return str(value) if reveal else mask_id(value)


def redact_raw(data, reveal: bool):
    """Recursively redact identifiers in nested WMI dictionaries and row lists."""
    if reveal:
        if isinstance(data, dict):
            return {key: redact_raw(value, reveal=True) for key, value in data.items()}
        if isinstance(data, list):
            return [redact_raw(value, reveal=True) for value in data]
        if isinstance(data, tuple):
            return tuple(redact_raw(value, reveal=True) for value in data)
        return data
    if isinstance(data, list):
        return [redact_raw(value, reveal=False) for value in data]
    if isinstance(data, tuple):
        return tuple(redact_raw(value, reveal=False) for value in data)
    if not isinstance(data, dict):
        return data
    out: dict = {}
    for key, value in data.items():
        if _identity_key(key) in _NORMALIZED_IDENTITY_FIELDS:
            out[key] = mask_id(value)
        else:
            out[key] = redact_raw(value, reveal=False)
    return out
