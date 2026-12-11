"""Detect whether Lenovo SIF / Vantage WMI is actually present."""

from __future__ import annotations

from dataclasses import dataclass, field


SIF_HINT = (
    "Install Lenovo System Interface Foundation (SIF) from Lenovo Support, "
    "then reboot."
)
VANTAGE_HINT = (
    "Install Lenovo Vantage or Commercial Vantage, then enable Group Policy "
    "'Write battery information to WMI table'. That policy writes "
    "root\\Lenovo on a schedule (daily/weekly/monthly). PSUM reads the table; "
    "it does not refresh it."
)
POLICY_HINT = (
    "Commercial Vantage policy: Write battery information to WMI table. "
    "Schedule type 0=daily, 1=weekly, 2=monthly. Time format HH:mm:ss. "
    "If Not Configured or Disabled, Lenovo_Battery will not be updated."
)
ADMIN_HINT = "Try again from an elevated PowerShell / Visual Studio."


@dataclass
class LenovoPresence:
    pywin32_ok: bool = False
    namespace_ok: bool = False
    battery_class_ok: bool = False
    battery_instance_ok: bool = False
    odometer_class_ok: bool = False
    odometer_instance_ok: bool = False
    services: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


def _classify_connect_error(message: str) -> list[str]:
    text = message.lower()
    notes = [f"Lenovo WMI connection failed: {message}"]
    if "no module named 'win32com'" in text:
        notes.append("pywin32 is missing in this Python. Run: python -m pip install pywin32")
        return notes
    if "invalid namespace" in text or "not found" in text or "0x8004100e" in text:
        notes.append("The root\\Lenovo namespace is not registered.")
        notes.append(SIF_HINT)
        notes.append(VANTAGE_HINT)
        return notes
    if "access" in text or "denied" in text or "0x80041003" in text:
        notes.append("WMI refused access to root\\Lenovo.")
        notes.append(ADMIN_HINT)
        return notes
    notes.append("SIF/Vantage may be missing, stopped, or not writing WMI classes.")
    notes.append(SIF_HINT)
    notes.append(VANTAGE_HINT)
    return notes


def _list_lenovo_services() -> list[str]:
    names: list[str] = []
    try:
        import win32com.client

        locator = win32com.client.Dispatch("WbemScripting.SWbemLocator")
        cim = locator.ConnectServer(".", r"root\cimv2")
        rows = cim.ExecQuery("SELECT Name, DisplayName, State FROM Win32_Service")
        needles = ("lenovo", "vantage", "imcontroller", "lsfsvc", "udc")
        for row in rows:
            props = {}
            for prop in row.Properties_:
                props[prop.Name] = prop.Value
            blob = f"{props.get('Name', '')} {props.get('DisplayName', '')}".lower()
            if any(n in blob for n in needles):
                names.append(
                    f"{props.get('DisplayName') or props.get('Name')} [{props.get('State')}]"
                )
    except Exception:
        return names
    return names


def probe_lenovo() -> LenovoPresence:
    info = LenovoPresence()
    try:
        import win32com.client  # noqa: F401
    except Exception as error:
        info.error = str(error)
        info.warnings = _classify_connect_error(str(error))
        return info
    info.pywin32_ok = True
    info.services = _list_lenovo_services()

    try:
        from psum.collector.lenovo_wmi import class_exists, connect_lenovo_wmi, query_class

        wmi = connect_lenovo_wmi()
        info.namespace_ok = True
        info.battery_class_ok = class_exists(wmi, "Lenovo_Battery")
        info.odometer_class_ok = class_exists(wmi, "Lenovo_Odometer")
        batteries = query_class(wmi, "Lenovo_Battery") if info.battery_class_ok else []
        odometers = query_class(wmi, "Lenovo_Odometer") if info.odometer_class_ok else []
        info.battery_instance_ok = bool(batteries)
        info.odometer_instance_ok = bool(odometers)
    except Exception as error:
        info.error = str(error)
        info.warnings = _classify_connect_error(str(error))
        if not info.services:
            info.warnings.append(
                "No Lenovo / Vantage / SIF Windows services were found."
            )
        else:
            info.warnings.append("Related services: " + "; ".join(info.services))
        return info

    if not info.battery_class_ok:
        info.warnings.append(
            "root\\Lenovo is present, but the Lenovo_Battery class is not registered."
        )
        info.warnings.append(VANTAGE_HINT)
    elif not info.battery_instance_ok:
        info.warnings.append(
            "root\\Lenovo is present, but Lenovo_Battery returned no instances."
        )
        info.warnings.append(VANTAGE_HINT)
        info.warnings.append(POLICY_HINT)
    if not info.odometer_class_ok:
        info.warnings.append("Lenovo_Odometer is not registered. Odometer data is optional.")
    elif not info.odometer_instance_ok:
        info.warnings.append(
            "Lenovo_Odometer returned no instances. "
            "Odometer data is optional and needs the CDRT/Vantage odometer writer."
        )
    if not info.services:
        info.warnings.append(
            "Warning: no Lenovo SIF/Vantage services were listed. "
            "Battery WMI may disappear after a reboot."
        )
    return info
