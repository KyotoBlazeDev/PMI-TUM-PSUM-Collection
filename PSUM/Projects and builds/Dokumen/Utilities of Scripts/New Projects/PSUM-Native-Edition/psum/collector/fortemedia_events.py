"""Read-only access to the Fortemedia Guard Windows event source."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


SOURCE_NAME = "KyotoBlazeDev-FortemediaGuard"
EVENT_DESCRIPTIONS = {
    1000: "Guard installed",
    1001: "Scheduled tasks removed",
    1100: "FMAPOService re-enabled",
    1101: "Running service stopped",
    1102: "Service disabled",
    1200: "Fortemedia driver-package set changed",
    1300: "Enforcement failure",
}


@dataclass(frozen=True)
class FortemediaGuardEvent:
    timestamp: datetime
    event_id: int
    level: str
    description: str
    details: str = ""


def event_description(event_id: int) -> str:
    return EVENT_DESCRIPTIONS.get(event_id, "Fortemedia Guard event")


def _level(event_type: int, win32evtlog) -> str:
    names = {
        win32evtlog.EVENTLOG_ERROR_TYPE: "Error",
        win32evtlog.EVENTLOG_WARNING_TYPE: "Warning",
        win32evtlog.EVENTLOG_INFORMATION_TYPE: "Information",
        win32evtlog.EVENTLOG_AUDIT_SUCCESS: "Audit success",
        win32evtlog.EVENTLOG_AUDIT_FAILURE: "Audit failure",
    }
    return names.get(event_type, "Unknown")


def read_fortemedia_guard_events(limit: int = 200) -> list[FortemediaGuardEvent]:
    """Return newest matching Application-log entries without changing the log."""
    if limit <= 0:
        return []
    try:
        import win32evtlog
        import win32evtlogutil
    except ImportError as error:
        raise RuntimeError("pywin32 is required to read Windows events") from error

    handle = win32evtlog.OpenEventLog(None, "Application")
    flags = win32evtlog.EVENTLOG_BACKWARDS_READ | win32evtlog.EVENTLOG_SEQUENTIAL_READ
    found: list[FortemediaGuardEvent] = []
    try:
        while len(found) < limit:
            records = win32evtlog.ReadEventLog(handle, flags, 0)
            if not records:
                break
            for record in records:
                if record.SourceName != SOURCE_NAME:
                    continue
                event_id = int(record.EventID) & 0xFFFF
                try:
                    details = win32evtlogutil.SafeFormatMessage(record, "Application")
                except Exception:
                    inserts = record.StringInserts or []
                    details = " · ".join(str(value) for value in inserts)
                found.append(
                    FortemediaGuardEvent(
                        timestamp=record.TimeGenerated,
                        event_id=event_id,
                        level=_level(record.EventType, win32evtlog),
                        description=event_description(event_id),
                        details=(details or "").strip(),
                    )
                )
                if len(found) >= limit:
                    break
    finally:
        win32evtlog.CloseEventLog(handle)
    return found
