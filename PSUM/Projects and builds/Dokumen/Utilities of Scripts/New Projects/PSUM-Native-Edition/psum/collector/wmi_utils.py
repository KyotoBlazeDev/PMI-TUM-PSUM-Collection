from __future__ import annotations

import re
import math
from typing import Any


WMI_EMPTY = {None, "", "N/A", "NA", "Unknown", "null", "Null", "NULL", "None"}
BATTERY_UNKNOWN_ULONG = 0xFFFFFFFF
BATTERY_UNKNOWN_RATE = 0x80000000
WBEM_FLAG_RETURN_IMMEDIATELY = 0x10
WBEM_FLAG_FORWARD_ONLY = 0x20


def normalize_key(name: str) -> str:
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def properties_to_dict(obj) -> dict[str, Any]:
    raw: dict[str, Any] = {}
    for prop in obj.Properties_:
        name = prop.Name
        if str(name).startswith("__"):
            continue
        try:
            raw[name] = prop.Value
        except Exception:
            raw[name] = None
    return raw


def query_class(wmi, class_name: str) -> list[dict[str, Any]]:
    """Return all rows from a WMI class, or an empty list when unavailable."""
    try:
        objects = wmi.ExecQuery(
            f"SELECT * FROM {class_name}",
            "WQL",
            WBEM_FLAG_RETURN_IMMEDIATELY | WBEM_FLAG_FORWARD_ONLY,
        )
        return [properties_to_dict(obj) for obj in objects]
    except Exception:
        # Individual WMI classes are optional and vary by machine/firmware.
        return []


def lookup(props: dict[str, Any], *names: str) -> Any:
    value, _key = lookup_with_key(props, *names)
    return value


def lookup_with_key(
    props: dict[str, Any], *names: str
) -> tuple[Any, str | None]:
    by_norm: dict[str, tuple[str, Any]] = {}
    for key, value in props.items():
        by_norm[normalize_key(key)] = (key, value)
    for name in names:
        hit = by_norm.get(normalize_key(name))
        if hit is None:
            continue
        original, value = hit
        if value is None or (isinstance(value, str) and value in WMI_EMPTY):
            continue
        return value, original
    return None, None


def parse_number(value: Any) -> float | None:
    """Parse WMI numbers, including Lenovo formatted strings such as ``39,96Wh``."""
    if value is None or (isinstance(value, str) and value.strip().lower() in {"", "n/a", "na", "unknown", "null", "none"}):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            number = float(value)
        except OverflowError:
            return None
        return number if math.isfinite(number) else None
    if not isinstance(value, str):
        return None
    text = str(value).strip()
    if not text:
        return None
    # Odometer-style "Battery 0: 305" / "Drive 0: 10/20" — use the last chunk
    # only when the string is a labeled counter, not a time like "32 minutes".
    if ":" in text and re.match(r"^[A-Za-z].*:", text):
        text = text.split(":")[-1].strip()
    text = (
        text.replace("℃", "C")
        .replace("°C", "C")
        .replace("°", "")
    )
    match = re.search(r"([+-]?\d+(?:[.,]\d+)*)", text)
    if not match:
        return None
    number_text = match.group(1)
    if "," in number_text and "." in number_text:
        # 1.234,56 vs 1,234.56 — last separator wins as decimal
        if number_text.rfind(",") > number_text.rfind("."):
            number_text = number_text.replace(".", "").replace(",", ".")
        else:
            number_text = number_text.replace(",", "")
    elif "," in number_text:
        number_text = number_text.replace(",", ".")
    try:
        number = float(number_text)
        return number if math.isfinite(number) else None
    except ValueError:
        return None


def parse_int(value: Any) -> int | None:
    number = parse_number(value)
    if number is None:
        return None
    return int(round(number))


def parse_pack_id(value: Any) -> int | None:
    """Battery instance id only. Do not mine digits out of ACPI paths first."""
    if value is None or (isinstance(value, str) and value in WMI_EMPTY):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    text = str(value).strip()
    if re.fullmatch(r"\d+", text):
        return int(text)
    # ACPI InstanceName / DeviceID: ACPI\\PNP0C0A\\1
    match = re.search(r"\\(\d+)$", text)
    if match:
        return int(match.group(1))
    match = re.search(r"(?:battery|pack|tag)\s*#?\s*(\d+)$", text, re.I)
    if match:
        return int(match.group(1))
    return None


def to_wh(value: Any) -> float | None:
    number = parse_number(value)
    if number is None or number == BATTERY_UNKNOWN_ULONG:
        return None
    # ACPI / most Lenovo capacity fields are milliwatt-hours.
    return number / 1000.0 if number > 200 else number


def to_capacity_wh(value: Any) -> float | None:
    """Convert design/FCC energy, where zero or negative means unavailable."""
    capacity = to_wh(value)
    return capacity if capacity is not None and capacity > 0 else None


def to_percentage(value: Any) -> int | None:
    """Accept only a physically valid battery percentage."""
    percent = parse_int(value)
    return percent if percent is not None and 0 <= percent <= 100 else None


def to_volts(value: Any) -> float | None:
    number = parse_number(value)
    if number is None or number == BATTERY_UNKNOWN_ULONG:
        return None
    if number <= 0:
        return None
    return number / 1000.0 if number > 100 else number


def to_watts(value: Any) -> float | None:
    number = parse_number(value)
    if number is None or abs(number) == BATTERY_UNKNOWN_RATE:
        return None
    return number / 1000.0 if abs(number) > 200 else number


def to_celsius(value: Any) -> float | None:
    number = parse_number(value)
    if number is None:
        return None
    # root\wmi BatteryTemperature is often tenths of a Kelvin.
    if number > 200:
        return (number / 10.0) - 273.15
    return number


def decode_chemistry(value: Any) -> str | None:
    """Decode the four-character chemistry code used by BatteryStaticData."""
    if value is None:
        return None
    mapping = {
        "LION": "Li-Ion",
        "Li-I": "Li-Ion",
        "LiOn": "Li-Ion",
        "LIP": "Li-Poly",
        "NiMH": "NiMH",
        "NiCd": "NiCd",
        "NiZn": "NiZn",
        "PbAc": "Lead Acid",
        "RAM": "Rechargeable Alkaline-Manganese",
    }
    if isinstance(value, str) and not value.isdigit():
        text = value.strip()
        return mapping.get(text, text or None)
    try:
        number = int(value)
    except (TypeError, ValueError):
        return str(value)
    # BatteryStaticData.Chemistry is often a little-endian fourcc.
    try:
        fourcc = number.to_bytes(4, "little").decode("ascii", errors="ignore")
        fourcc = "".join(ch for ch in fourcc if ch.isprintable()).strip()
        return mapping.get(fourcc, fourcc or str(number))
    except OverflowError:
        return str(number)


def decode_cim_chemistry(value: Any) -> str | None:
    """Decode the documented CIM_Battery/Win32_Battery uint16 enumeration."""
    number = parse_int(value)
    if number is None:
        return None
    return {
        1: "Other",
        2: "Unknown",
        3: "Lead Acid",
        4: "NiCd",
        5: "NiMH",
        6: "Li-Ion",
        7: "Zinc Air",
        8: "Li-Poly",
    }.get(number, f"Unknown ({number})")


def parse_ssd_activity(raw: str | None) -> tuple[int | None, int | None]:
    """Parse CDRT-style ``Drive 0: reads/writes`` if present."""
    if not raw:
        return None, None
    match = re.search(r"(\d+)\s*/\s*(\d+)", str(raw))
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2))
