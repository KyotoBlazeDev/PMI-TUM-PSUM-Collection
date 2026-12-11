from psum.analysis.health import analyze_health
from psum.analysis.quality import catalog_fields, classify_source_plan
from psum.collector import merge_battery
from psum.collector.windows_wmi import collect_windows_battery
from psum.models.battery import BatteryData
from psum.models.quality import Origin, SourceRole


def _lenovo() -> BatteryData:
    return BatteryData(
        adapter=None,
        battery_id=0,
        manufacturer="SANYO",
        fru_part_number="LNV-01AV448",
        design_capacity_wh=39.96,
        full_charge_capacity_wh=22.94,
        remaining_capacity_wh=8.36,
        remaining_percentage=None,
        cycle_count=331,
        voltage=11.21,
        wattage=0.0,
        temperature_c=None,
        status="NoActivity",
        condition=None,
        battery_health="Green",
        firmware_version=None,
        device_chemistry="Li-Ion",
        source="Lenovo WMI",
        primary_source="Lenovo WMI",
        lenovo_health="Green",
        provenance={
            "remaining_capacity_wh": "Lenovo_Battery.RemainingCapacity",
            "full_charge_capacity_wh": "Lenovo_Battery.FullChargeCapacity",
            "design_capacity_wh": "Lenovo_Battery.DesignCapacity",
            "lenovo_health": "Lenovo_Battery.BatteryHealth",
            "cycle_count": "Lenovo_Battery.CycleCount",
        },
        raw_lenovo={"BatteryHealth": "Green"},
    )


def _windows():
    return collect_windows_battery(
        {
            "BatteryStaticData": {},
            "BatteryFullChargedCapacity": {},
            "BatteryStatus": {},
            "BatteryCycleCount": {},
            "BatteryTemperature": {"Temperature": 3001},
            "Win32_Battery": {"EstimatedChargeRemaining": 100},
        }
    )


def test_supplement_not_called_fallback():
    plan = classify_source_plan(
        primary_available=True,
        primary_name="Lenovo WMI",
        secondary_available=True,
        secondary_name="Windows WMI",
        filled_fields=["remaining_percentage", "temperature_c"],
    )
    assert plan.fallback_used is False
    assert plan.supplement_used is True
    assert plan.primary == "Lenovo WMI"
    assert plan.supplements == ["Windows WMI"]
    assert plan.label_data_sources() == "Lenovo WMI + Windows WMI"
    assert plan.label_fallback() == "no"


def test_fallback_only_when_primary_fails():
    plan = classify_source_plan(
        primary_available=False,
        primary_name="Lenovo WMI",
        secondary_available=True,
        secondary_name="Windows WMI",
        filled_fields=["remaining_percentage"],
    )
    assert plan.fallback_used is True
    assert plan.supplement_used is False
    assert plan.fallback == "Windows WMI"
    assert plan.label_fallback() == "Windows WMI"


def test_merge_marks_windows_as_supplement():
    merged = merge_battery(_lenovo(), _windows(), primary_available=True)
    assert merged is not None
    assert merged.fallback_used is False
    assert merged.supplement_used is True
    assert merged.remaining_percentage == 100
    assert merged.temperature_c is not None
    assert merged.source_plan.label_data_sources() == "Lenovo WMI + Windows WMI"


def test_merge_marks_windows_as_fallback_when_lenovo_missing():
    merged = merge_battery(None, _windows(), primary_available=False)
    assert merged is not None
    assert merged.fallback_used is True
    assert merged.supplement_used is False
    assert merged.source_plan.fallback == "Windows WMI"


def test_catalog_origins_and_gauge_warning():
    merged = merge_battery(_lenovo(), _windows(), primary_available=True)
    assert merged is not None
    health = analyze_health(merged)
    catalog = catalog_fields(merged, health)

    remaining = catalog["remaining_capacity_wh"]
    assert remaining.origin is Origin.MEASURED
    assert remaining.role is SourceRole.PRIMARY
    assert remaining.unit == "Wh"
    assert remaining.source == "Lenovo_Battery.RemainingCapacity"

    gauge = catalog["remaining_percentage"]
    assert gauge.value == 100
    assert gauge.origin is Origin.MEASURED
    assert gauge.role is SourceRole.SUPPLEMENT
    assert gauge.reason == "reported gauge disagrees with remaining/FCC"
    assert gauge.confidence <= 0.40

    fill = catalog["implied_charge_pct"]
    assert fill.origin is Origin.UNAVAILABLE
    assert fill.value is None
    assert health.reported_charge_pct == 100

    life = catalog["cycle_life_used_pct"]
    assert life.origin is Origin.ESTIMATED

    temp = catalog["temperature_c"]
    assert temp.origin is Origin.MEASURED
    assert temp.role is SourceRole.SUPPLEMENT

    missing_fw = catalog.get("adapter_wattage_w")
    assert missing_fw is not None
    assert missing_fw.origin is Origin.UNAVAILABLE

    health_field = catalog["capacity_health_pct"]
    assert health_field.origin is Origin.UNAVAILABLE
    assert health_field.value is None
    assert "uncertain" in health_field.reason


def test_unavailable_temperature_when_neither_source_has_it():
    battery = _lenovo()
    health = analyze_health(battery)
    catalog = catalog_fields(battery, health)
    assert catalog["temperature_c"].origin is Origin.UNAVAILABLE
    assert catalog["temperature_c"].value is None
