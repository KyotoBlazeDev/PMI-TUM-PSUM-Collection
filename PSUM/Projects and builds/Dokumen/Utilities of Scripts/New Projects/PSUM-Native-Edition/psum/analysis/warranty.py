"""Lenovo warranty date parsing and remaining-time labels."""

from __future__ import annotations

from datetime import date, datetime
import re

from psum.i18n import format_date, format_datetime, tr


_URL = re.compile(r"https?://[^\s<>\])]+", re.IGNORECASE)
PCDSA_GLOBAL_URL = "https://support.lenovo.com/solutions/ht503492"


def parse_warranty_date(value: str | None) -> date | None:
    if not value:
        return None
    text = str(value).strip()
    # WMI DMTF timestamps begin with YYYYMMDDHHMMSS. Lenovo also commonly
    # publishes a compact YYYYMMDD date.
    if len(text) >= 8 and text[:8].isdigit():
        try:
            return datetime.strptime(text[:8], "%Y%m%d").date()
        except ValueError:
            pass
    for pattern in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
    ):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def parse_warranty_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if len(text) >= 14 and text[:14].isdigit():
        try:
            return datetime.strptime(text[:14], "%Y%m%d%H%M%S")
        except ValueError:
            pass
    for pattern in (
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
    ):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    return None


def format_warranty_date(value: str | None, *, include_time: bool = False) -> str | None:
    parsed_datetime = parse_warranty_datetime(value)
    if parsed_datetime is not None:
        return format_datetime(parsed_datetime) if include_time else format_date(parsed_datetime)
    parsed_date = parse_warranty_date(value)
    return format_date(parsed_date) if parsed_date is not None else value


def warranty_remaining_label(value: str | None, *, today: date | None = None) -> str | None:
    end = parse_warranty_date(value)
    if end is None:
        return None
    current = today or date.today()
    days = (end - current).days
    formatted = format_date(end)
    if days > 1:
        return tr("{days} days remaining (until {date})", days=days, date=formatted)
    if days == 1:
        return tr("1 day remaining (until {date})", date=formatted)
    if days == 0:
        return tr("Expires today ({date})", date=formatted)
    elapsed = abs(days)
    if elapsed == 1:
        return tr("Expired 1 day ago ({date})", date=formatted)
    return tr("Expired {days} days ago ({date})", days=elapsed, date=formatted)


def adp_agreement_url(name: str | None, description: str | None) -> str | None:
    """Return Lenovo's PCDSA link only for Accidental Damage Protection."""
    combined = f"{name or ''} {description or ''}"
    is_adp = bool(
        re.search(r"\bADP\b", combined, re.IGNORECASE)
        or "accidental damage protection" in combined.casefold()
    )
    if not is_adp:
        return None
    for url in _URL.findall(description or ""):
        if "support.lenovo.com" in url.casefold() and "ht503492" in url.casefold():
            return PCDSA_GLOBAL_URL
    return None
