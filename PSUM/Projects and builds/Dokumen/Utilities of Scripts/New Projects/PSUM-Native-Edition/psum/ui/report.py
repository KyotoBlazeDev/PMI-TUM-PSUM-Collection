from __future__ import annotations

from datetime import datetime

from psum.analysis.power_status import summarize_power
from psum.config import SETTINGS
from psum.i18n import format_datetime
from psum.privacy import redact_raw, show_id
from psum.analysis.calibration import CalibrationStatus
from psum.analysis.health import HealthReport
from psum.analysis.reliability import ReliabilityReport
from psum.analysis.resistance import LoadResistance, ResistanceEstimate
from psum.analysis.trends import TrendReport
from psum.models.battery import BatteryData
from psum.models.odometer import OdometerData
from psum.models.system import SystemInfo


def fmt(value, digits: int | None = None, suffix: str = "") -> str:
    if value is None:
        return "N/A"
    if isinstance(value, datetime):
        return f"{format_datetime(value)}{suffix}"
    if digits is None:
        return f"{value}{suffix}"
    return f"{value:.{digits}f}{suffix}"


def fmt_capacity(energy_wh, design_voltage_v) -> str:
    """Format stored energy with a design-voltage-derived charge capacity."""
    energy = fmt(energy_wh, 2, " Wh")
    if energy_wh is None or design_voltage_v is None or design_voltage_v <= 0:
        return energy
    capacity_mah = energy_wh * 1000 / design_voltage_v
    return f"{energy} ({capacity_mah:.0f} mAh, derived)"


def _print_raw_dict(title: str, data: dict, indent: str = "  ") -> None:
    print(title)
    if not data:
        print(f"{indent}(none)")
        return
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{indent}{key}:")
            if not value:
                print(f"{indent}  (none)")
                continue
            for inner_k, inner_v in value.items():
                print(f"{indent}  {inner_k}: {inner_v}")
        else:
            print(f"{indent}{key}: {value}")


def print_diagnostics(
    battery: BatteryData,
    odometer: OdometerData | None,
    show_ids: bool = False,
) -> None:
    print("[ RAW LENOVO WMI ]")
    _print_raw_dict(
        "  Lenovo_Battery / merged raw_lenovo",
        redact_raw(battery.raw_lenovo, show_ids),
    )
    if odometer and odometer.raw:
        _print_raw_dict("  Lenovo_Odometer", redact_raw(odometer.raw, show_ids))
    print()
    print("[ RAW WINDOWS WMI ]")
    _print_raw_dict("  classes", redact_raw(battery.raw_windows, show_ids))
    print()
    print("[ PROVENANCE ]")
    if battery.provenance:
        for field, source in battery.provenance.items():
            print(f"  {field}: {source}")
    else:
        print("  (none)")
    print()
    print("[ DATA QUALITY ]")
    if battery.quality:
        for name, item in battery.quality.items():
            print(
                f"  {name}: value={item.value} unit={item.unit} "
                f"origin={item.origin.value} role={item.role.value} "
                f"family={item.source_family} source={item.source} "
                f"confidence={item.confidence:.2f}"
            )
            if item.reason:
                print(f"    reason: {item.reason}")
    else:
        print("  (none)")
    print()


def print_report(
    battery: BatteryData,
    health: HealthReport,
    reliability: ReliabilityReport,
    odometer: OdometerData | None = None,
    system: SystemInfo | None = None,
    calibration: CalibrationStatus | None = None,
    trend: TrendReport | None = None,
    resistance: ResistanceEstimate | None = None,
    load: LoadResistance | None = None,
    show_raw: bool = False,
    warnings: list[str] | None = None,
    policy=None,
    show_ids: bool = False,
) -> None:
    if show_raw:
        print_diagnostics(battery, odometer, show_ids=show_ids)

    if warnings:
        print("[ WARNINGS ]")
        for note in warnings:
            print(f" ! {note}")
        print()

    print("=" * 47)
    print(" POWER SIMPLE UTILITY MANAGEMENT")
    print("          NATIVE EDITION")
    print("=" * 47)

    print("[ SYSTEM INFO ]")
    if system:
        print(f" Device      : {fmt(system.name)}")
        print(f" Model       : {fmt(system.manufacturer)} {fmt(system.model)}")
        print(f" BIOS        : {fmt(system.bios_version)}")
        print(f" Serial      : {show_id(system.serial_number, show_ids)}")
    else:
        print(" Device      : N/A")
        print(" Model       : N/A")
        print(" BIOS        : N/A")
    print(" Environment : Native Python / WMI")
    print()

    meter = summarize_power(battery)
    print("[ POWER STATUS ]")
    print(f" Current source   : {meter.source}")
    print(f" Battery state    : {meter.state}")
    for warning in meter.warnings:
        print(f" Warning          : {warning}")
    print(f" Battery remaining: {fmt(meter.remaining_pct, suffix='%')}")
    print(f" Power            : {fmt(meter.power_w, 2, ' W')}")
    time_tag = "" if meter.estimated_time_origin == "measured" else f" [{meter.estimated_time_origin.upper()}]"
    print(f" Estimated time   : {meter.estimated_time}{time_tag}")
    print()
    print("[ BATTERY ALERTS / POLICY ]")
    print(f" Low battery      : {SETTINGS.alerts.low_battery_pct}%")
    print(f" Critical battery : {SETTINGS.alerts.critical_battery_pct}%")
    print(f" Health warning   : {SETTINGS.alerts.health_warning_pct:.0f}%")
    print(f" Health critical  : {SETTINGS.alerts.health_critical_pct:.0f}%")
    print(
        " Temp advisory    : "
        f"{SETTINGS.alerts.elevated_battery_temperature_c:g} °C [PSUM THRESHOLD]"
    )
    print(f" Notify           : {SETTINGS.alerts.notify}")
    print()

    print("[ BATTERY STATUS ]")
    print(f" Reported Gauge   : {fmt(battery.remaining_percentage, suffix='%')}")
    print(f" Remaining        : {fmt_capacity(battery.remaining_capacity_wh, battery.design_voltage_v)}")
    print(f" FCC              : {fmt_capacity(battery.full_charge_capacity_wh, battery.design_voltage_v)}")
    print(f" Design Capacity  : {fmt_capacity(battery.design_capacity_wh, battery.design_voltage_v)}")
    print(f" Energy Fill      : {fmt(health.implied_charge_pct, 1, '%')}")
    if health.percent_inconsistent:
        print(f" Warning          : {health.uncertainty_reason}")
    print(f" Cycle Count      : {fmt(battery.cycle_count)}")
    print(f" Voltage          : {fmt(battery.voltage, 2, ' V')}")
    print(f" Temperature      : {fmt(battery.temperature_c, 1, ' °C')}")
    print(f" Power            : {fmt(battery.wattage, 2, ' W')}")
    class_label = health.capacity_class or "N/A"
    print(f" Capacity Health  : {fmt(health.capacity_health_pct, 2, '%')} [{class_label}]")
    print(f" Capacity Wear    : {fmt(health.capacity_wear_pct, 2, '%')}")
    print(
        f" Cycle Life Used  : {fmt(health.cycle_life_used_pct, 1, '%')} [ESTIMATE]"
        f" (ref {health.cycle_life_reference})"
    )
    print(f" Status           : {fmt(battery.status)}")
    print(f" Condition        : {fmt(battery.condition)}")
    print(f" Adapter          : {fmt(battery.adapter)}")
    print(f" Manufacturer     : {fmt(battery.manufacturer)}")
    print(f" Chemistry        : {fmt(battery.device_chemistry)}")
    print(f" FRU              : {fmt(battery.fru_part_number)}")
    print(f" Barcode          : {fmt(battery.barcode)}")
    print(f" Serial           : {show_id(battery.serial_number, show_ids)}")
    print(f" Manufactured     : {fmt(battery.manufacture_date)}")
    print(f" Firmware Version : {fmt(battery.firmware_version)}")
    if battery.charge_completion_time:
        print(f" To Full          : {fmt(battery.charge_completion_time)}")
    print()

    print("[ BATTERY SOURCE ]")
    plan = battery.source_plan
    if plan:
        print(f" Primary Source   : {fmt(plan.primary)}")
        print(f" Data Sources     : {plan.label_data_sources()}")
        print(f" Supplement       : {plan.label_supplement()}")
        print(f" Fallback         : {plan.label_fallback()}")
    else:
        print(f" Primary Source   : {fmt(battery.primary_source or battery.source)}")
        print(f" Data Sources     : {fmt(battery.source)}")
        print(f" Supplement       : {'Windows WMI' if battery.supplement_used else 'none'}")
        print(f" Fallback         : {'yes' if battery.fallback_used else 'no'}")
    print(f" Lenovo Health    : {fmt(health.lenovo_health)}")
    print(" Access           : read-only query of Lenovo WMI")
    print(" Note             : Lenovo WMI is a scheduled Vantage snapshot,")
    print("                    not a live ACPI refresh. Windows WMI is live.")
    if policy is not None:
        enabled = policy.wmi_battery_enabled
        state = "on" if enabled else "off" if enabled is False else "unknown"
        print(f" Vantage policy   : wmi-battery {state}")
        print(f" Schedule         : {fmt(policy.schedule_type_label)} at {fmt(policy.schedule_time)}")
        print(f" Registry         : HKLM\\{policy.key_path}")
    print(f" Learn more       : {SETTINGS.lenovo_battery_help_url}")
    print()
    print("[ VANTAGE WMI SNAPSHOT ]")
    if policy is None:
        print(" Schedule         : N/A")
        print(" PSUM query       : N/A")
    else:
        sched = " ".join(
            part for part in (policy.schedule_type_label, policy.schedule_time) if part
        ) or "N/A"
        print(f" Schedule         : {sched}")
        print(" Timing           : Vantage internal clock, not Task Scheduler")
        print(f" Battery stamp    : {fmt(policy.battery_stamp)}")
        print(f" PSUM query       : {fmt(policy.psum_queried_at)}")
    print()

    print("[ RELIABILITY ]")
    print(f" Score            : {reliability.score} / 100")
    print(f" Status           : {reliability.classification}")
    if reliability.deductions:
        print(" Deductions:")
        for item in reliability.deductions:
            print(f"   {item}")
    print()

    print("[ LOAD ]")
    if load is None or load.ohms is None:
        print(" Load resistance  : N/A")
        if load is not None:
            print(f" Note             : {load.reason}")
    else:
        print(f" Current          : {fmt(load.current_a, 3, ' A')} [DERIVED]")
        print(f" Load resistance  : {load.ohms:.3f} Ω [DERIVED]")
        print(f" Note             : {load.reason}")
    print()

    if resistance is not None:
        print("[ INTERNAL RESISTANCE ]")
        if resistance.milliohms is None:
            print(" Value            : unavailable")
        else:
            tag = "ESTIMATED" if resistance.estimated else "measured"
            print(f" Value            : {resistance.milliohms:.1f} mΩ [{tag}]")
        print(f" Note             : {resistance.reason}")
        print()

    print("[ ODOMETER ]")
    if odometer:
        print(f" System ID        : {show_id(odometer.system_id, show_ids)}")
        print(f" CPU Uptime       : {fmt(odometer.cpu_uptime)} (Lenovo_Odometer.CPU_Uptime, hours S0)")
        print(f" Shock Events     : {fmt(odometer.shock_events)} (Lenovo_Odometer.Shock_events)")
        print(f" Thermal Events   : {fmt(odometer.thermal_events)} (Lenovo_Odometer.Thermal_events)")
        print(f" Storage Activity : {fmt(odometer.ssd_read_write_count)}")
        if odometer.parsed_ssd_reads is not None:
            print(
                f"   parsed         : {odometer.parsed_ssd_reads} / "
                f"{odometer.parsed_ssd_writes} (CDRT reads/writes if pattern matches)"
            )
    else:
        print(" System ID        : N/A")
        print(" CPU Uptime       : N/A")
        print(" Storage Activity : N/A")
    print()

    print("[ CALIBRATION ]")
    if calibration:
        print(f" Status           : {calibration.state}")
        print(f" Eligible         : {'yes' if calibration.eligible else 'no'}")
        print(f" Reason           : {calibration.reason}")
        print(f" Last Observation : {fmt(calibration.last_observation)}")
        print(f" Next Eligible    : {fmt(calibration.next_eligible)}")
        print(f" Window Samples   : {calibration.observations_in_window}")
    else:
        print(" Status           : unknown")
    print()

    if trend is not None:
        print("[ TREND ]")
        print(f" Samples          : {trend.samples}")
        print(f" FCC change       : {fmt(trend.fcc_change_wh, 2, ' Wh')} ({fmt(trend.fcc_change_pct, 2, '%')})")
        print(f" Health change    : {fmt(trend.health_change_pct, 2, ' pts')}")
        print(f" Cycle change     : {fmt(trend.cycle_change)}")
        print(f" Note             : {trend.note}")
