from psum.collector import lenovo_wmi
from psum.collector.lenovo_wmi import warranty_from_props


def test_warranty_element_maps_known_fields_and_keeps_raw():
    raw = {
        "Element": "Battery",
        "Type": "Parts and Labor",
        "EndDate": "20271231",
        "Status": "Active",
        "SerialNumber": "PRIVATE-ID",
        "Provider": "Lenovo",
        "VendorField": "kept",
    }
    item = warranty_from_props(raw)
    assert item.element == "Battery"
    assert item.warranty_type == "Parts and Labor"
    assert item.end_date == "20271231"
    assert item.status == "Active"
    assert item.serial_number == "PRIVATE-ID"
    assert item.raw["VendorField"] == "kept"


def test_legacy_warranty_information_uses_same_model():
    item = warranty_from_props(
        {"StartDate": "20240101", "EndDate": "20270101"},
        "Lenovo_WarrantyInformation",
    )
    assert item.start_date == "20240101"
    assert item.source == "Lenovo_WarrantyInformation"


def test_collector_combines_dated_summary_and_coverage_elements(monkeypatch):
    monkeypatch.setattr(lenovo_wmi, "connect_lenovo_wmi", lambda: object())
    monkeypatch.setattr(lenovo_wmi, "class_exists", lambda _wmi, _name: True)

    def rows(_wmi, class_name):
        if class_name == "Lenovo_WarrantyInformation":
            return [{"Product": "ThinkPad", "EndDate": "20271231"}]
        return [{"Name": "3Y Premier Support", "Type": "UPGRADE"}]

    monkeypatch.setattr(lenovo_wmi, "query_class", rows)
    records = lenovo_wmi.collect_lenovo_warranty()
    assert len(records) == 2
    assert records[0].source == "Lenovo_WarrantyInformation"
    assert records[0].end_date == "20271231"
    assert records[1].source == "Lenovo_WarrantyElement"
    assert records[1].name == "3Y Premier Support"


def test_product_path_is_not_promoted_to_visible_name():
    item = warranty_from_props(
        {"Product": "THINKPAD/PF3KCETX", "SerialNumber": "PF3KCETX"},
        "Lenovo_WarrantyInformation",
    )
    assert item.name is None
    assert item.serial_number == "PF3KCETX"
