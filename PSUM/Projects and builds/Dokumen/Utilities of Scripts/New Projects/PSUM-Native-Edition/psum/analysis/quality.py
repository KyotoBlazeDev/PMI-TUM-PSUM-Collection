"""Build a TelemetryField catalog from an already-normalized snapshot."""

from __future__ import annotations

from psum.analysis.health import HealthReport
from psum.models.battery import BatteryData
from psum.models.quality import (
    FIELD_UNITS,
    Origin,
    SourcePlan,
    SourceRole,
    TelemetryField,
    confidence_for,
    family_from_source,
    role_for_family,
)

MEASURED_FIELDS = (
    "remaining_percentage",
    "remaining_capacity_wh",
    "full_charge_capacity_wh",
    "design_capacity_wh",
    "voltage",
    "wattage",
    "temperature_c",
    "cycle_count",
    "status",
    "manufacturer",
    "device_chemistry",
    "fru_part_number",
    "firmware_version",
    "lenovo_health",
    "adapter_wattage_w",
)


def _origin_for_scalar(value, family: str | None) -> Origin:
    if value is None:
        return Origin.UNAVAILABLE
    if family == "Example":
        return Origin.EXAMPLE
    return Origin.MEASURED


def catalog_fields(
    battery: BatteryData,
    health: HealthReport | None = None,
) -> dict[str, TelemetryField]:
    plan = battery.source_plan or SourcePlan(primary=battery.primary_source)
    stamp = battery.collected_at
    catalog: dict[str, TelemetryField] = {}

    for name in MEASURED_FIELDS:
        value = getattr(battery, name, None)
        source = battery.provenance.get(name)
        family = family_from_source(source) or (
            plan.primary if value is not None else None
        )
        origin = _origin_for_scalar(value, family)
        role = role_for_family(family, plan)
        degraded = name == "remaining_percentage" and bool(
            health and health.percent_inconsistent
        )
        reason = None
        if origin is Origin.UNAVAILABLE:
            reason = "property not present on any collector"
        elif degraded:
            reason = "reported gauge disagrees with remaining/FCC"
        catalog[name] = TelemetryField(
            name=name,
            value=value,
            unit=FIELD_UNITS.get(name),
            source=source,
            source_family=family,
            role=role if origin is not Origin.UNAVAILABLE else SourceRole.PRIMARY,
            origin=origin,
            timestamp=stamp,
            confidence=confidence_for(origin, role, degraded=degraded),
            reason=reason,
        )

    if health is not None:
        derived = (
            ("capacity_health_pct", health.capacity_health_pct, Origin.DERIVED,
             "FCC / design capacity"),
            ("capacity_wear_pct", health.capacity_wear_pct, Origin.DERIVED,
             "100 - capacity health"),
            ("implied_charge_pct", health.implied_charge_pct, Origin.DERIVED,
             "remaining / FCC"),
            ("cycle_life_used_pct", health.cycle_life_used_pct, Origin.ESTIMATED,
             f"cycle count / {health.cycle_life_reference} reference cycles"),
        )
        for name, value, origin, reason in derived:
            present = value is not None
            catalog[name] = TelemetryField(
                name=name,
                value=value,
                unit=FIELD_UNITS.get(name),
                source="PSUM analysis",
                source_family="PSUM",
                role=SourceRole.DERIVED,
                origin=origin if present else Origin.UNAVAILABLE,
                timestamp=stamp,
                confidence=confidence_for(
                    origin if present else Origin.UNAVAILABLE,
                    SourceRole.DERIVED,
                ),
                reason=reason if present else (health.uncertainty_reason or "inputs unavailable"),
            )
    return catalog


def classify_source_plan(
    *,
    primary_available: bool,
    primary_name: str | None,
    secondary_available: bool,
    secondary_name: str | None,
    filled_fields: list[str],
) -> SourcePlan:
    """Primary + supplement vs true fallback."""
    plan = SourcePlan()
    if primary_available:
        plan.primary = primary_name or "Lenovo WMI"
        plan.data_sources.append(plan.primary)
        plan.primary_failed = False
        if secondary_available and filled_fields:
            plan.supplement_used = True
            plan.supplements.append(secondary_name or "Windows WMI")
            if plan.supplements[0] not in plan.data_sources:
                plan.data_sources.append(plan.supplements[0])
        elif secondary_available:
            # Secondary ran but added nothing — still list it only if wanted.
            pass
        plan.fallback_used = False
        plan.fallback = None
        return plan

    plan.primary_failed = True
    plan.primary = primary_name
    if secondary_available:
        plan.fallback_used = True
        plan.fallback = secondary_name or "Windows WMI"
        plan.data_sources.append(plan.fallback)
    return plan
