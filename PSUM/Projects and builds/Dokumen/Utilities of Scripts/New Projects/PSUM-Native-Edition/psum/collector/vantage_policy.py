"""Read Commercial Vantage policy. Never write it.

Commercial Vantage policy → wmi-battery=on → Vantage internal timing
→ Lenovo_Battery snapshot → PSUM reads it.

Do not assume Policy schedule maps to a Windows scheduled task.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

POLICY_KEY = r"SOFTWARE\Policies\Lenovo\Commercial Vantage"
VALUE_ENABLED = "feature.device-settings.power.wmi-battery"
VALUE_TYPE = "feature.device-settings.power.wmi-battery.scheduletype"
VALUE_DAY = "feature.device-settings.power.wmi-battery.scheduleday"
VALUE_TIME = "feature.device-settings.power.wmi-battery.scheduletime"

SCHEDULE_TYPES = {
    "0": "daily",
    "1": "weekly",
    "2": "monthly",
}


@dataclass
class VantagePolicy:
    key_path: str = POLICY_KEY
    present: bool = False
    wmi_battery_enabled: bool | None = None
    schedule_type: str | None = None
    schedule_type_label: str | None = None
    schedule_day: str | None = None
    schedule_time: str | None = None
    raw: dict[str, str] = None
    error: str | None = None
    task_path: str | None = None
    last_attempt: datetime | None = None
    last_success: datetime | None = None
    next_run: datetime | None = None
    result_code: int | None = None
    result_label: str | None = None
    battery_stamp: str | None = None
    psum_queried_at: datetime | None = None
    task_error: str | None = None
    discovered_tasks: list[str] = None

    def __post_init__(self) -> None:
        if self.raw is None:
            self.raw = {}
        if self.discovered_tasks is None:
            self.discovered_tasks = []

    def query_allowed(self) -> bool:
        """True when policy explicitly enables writing into Lenovo WMI."""
        return self.wmi_battery_enabled is True


def as_local_time(value: datetime | None) -> datetime | None:
    """Convert an aware timestamp to the computer's local timezone for display."""
    if value is None:
        return None
    if value.tzinfo is None:
        # Windows Task Scheduler timestamps are already expressed in local time.
        return value
    return value.astimezone()


def _read_value(hive, name: str):
    try:
        value, _kind = __import__("winreg").QueryValueEx(hive, name)
        return value
    except FileNotFoundError:
        return None
    except OSError:
        return None


def read_vantage_policy() -> VantagePolicy:
    policy = VantagePolicy()
    try:
        winreg = __import__("winreg")
    except ImportError:
        policy.error = "winreg unavailable (not Windows)"
        return policy

    try:
        hive = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, POLICY_KEY)
    except FileNotFoundError:
        policy.error = f"Policy key not found: HKLM\\{POLICY_KEY}"
        return policy
    except OSError as error:
        policy.error = str(error)
        return policy

    policy.present = True
    enabled = _read_value(hive, VALUE_ENABLED)
    schedule_type = _read_value(hive, VALUE_TYPE)
    schedule_day = _read_value(hive, VALUE_DAY)
    schedule_time = _read_value(hive, VALUE_TIME)

    if enabled is not None:
        policy.wmi_battery_enabled = bool(int(enabled))
    if schedule_type is not None:
        policy.schedule_type = str(schedule_type)
        policy.schedule_type_label = SCHEDULE_TYPES.get(
            str(schedule_type), str(schedule_type)
        )
    if schedule_day is not None:
        policy.schedule_day = str(schedule_day)
    if schedule_time is not None:
        policy.schedule_time = str(schedule_time)

    policy.raw = {
        VALUE_ENABLED: str(enabled) if enabled is not None else "",
        VALUE_TYPE: str(schedule_type) if schedule_type is not None else "",
        VALUE_DAY: str(schedule_day) if schedule_day is not None else "",
        VALUE_TIME: str(schedule_time) if schedule_time is not None else "",
    }
    _attach_task_status(policy)
    return policy


TASK_ROOTS = (r"\Lenovo",)
TASK_NAME_HINTS = (
    "battery",
    "wmi",
    "gauge",
    "devicesetting",
    "device-settings",
    "heartbeat",
)


def _ole_datetime(value):
    if value is None:
        return None
    try:
        year = int(getattr(value, "year", 0) or 0)
        if year < 1990:
            return None
        return datetime(
            year,
            int(value.month),
            int(value.day),
            int(value.hour),
            int(value.minute),
            int(value.second),
        )
    except Exception:
        text = str(value)
        if not text or text.startswith("1899"):
            return None
        try:
            return datetime.fromisoformat(text.replace("Z", ""))
        except ValueError:
            return None


def _attach_task_status(policy: VantagePolicy) -> None:
    try:
        import win32com.client
    except Exception as error:
        policy.task_error = f"Task Scheduler COM unavailable: {error}"
        return
    try:
        service = win32com.client.Dispatch("Schedule.Service")
        service.Connect()
    except Exception as error:
        policy.task_error = f"Task Scheduler connect failed: {error}"
        return

    found: list[tuple[object, str]] = []
    try:
        def walk(folder) -> None:
            try:
                tasks = folder.GetTasks(0)
            except Exception:
                tasks = []
            for task in tasks:
                name = str(getattr(task, "Name", ""))
                path = str(getattr(task, "Path", name))
                policy.discovered_tasks.append(path)
                found.append((task, path))
            try:
                subs = folder.GetFolders(0)
            except Exception:
                return
            for sub in subs:
                walk(sub)

        for root_path in TASK_ROOTS:
            try:
                walk(service.GetFolder(root_path))
            except Exception:
                continue
    except Exception as error:
        policy.task_error = str(error)
        return

    chosen = None
    for task, path in found:
        name = path.lower()
        if any(hint in name for hint in TASK_NAME_HINTS):
            chosen = task
            policy.task_path = path
            break

    if chosen is None:
        listing = ", ".join(policy.discovered_tasks[:12]) or "(none)"
        policy.task_error = (
            "No battery/WMI Task Scheduler job under \\Lenovo. "
            "Commercial Vantage often writes Lenovo_Battery from LenovoVantageService "
            "using the policy clock, not a visible Schedule task. "
            f"Tasks found: {listing}"
        )
        policy.result_label = "not a scheduled task"
        return

    policy.last_attempt = _ole_datetime(getattr(chosen, "LastRunTime", None))
    policy.next_run = _ole_datetime(getattr(chosen, "NextRunTime", None))
    try:
        policy.result_code = int(chosen.LastTaskResult)
    except Exception:
        policy.result_code = None
    if policy.result_code == 0:
        policy.result_label = "SUCCESS"
        policy.last_success = policy.last_attempt
    elif policy.result_code is None:
        policy.result_label = "unknown"
    else:
        policy.result_label = f"FAILED (0x{policy.result_code & 0xFFFFFFFF:X})"


def stamp_battery_update(policy: VantagePolicy, raw_lenovo: dict | None) -> None:
    """Use a Lenovo_Battery timestamp property if Vantage published one."""
    if not raw_lenovo:
        return
    wanted = {
        "lastupdatetime",
        "lastupdated",
        "timestamp",
        "updated",
        "collectiontime",
    }
    for actual, value in raw_lenovo.items():
        if actual.replace("_", "").lower() in wanted and value not in (None, "", "null"):
            policy.battery_stamp = str(value)
            return
