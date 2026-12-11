from psum.privacy import mask_id, redact_raw, show_id


def test_mask_keeps_last_four():
    assert mask_id("PF3KCETX") == "••••CETX"
    assert show_id("PF3KCETX", reveal=False) == "••••CETX"
    assert show_id("PF3KCETX", reveal=True) == "PF3KCETX"


def test_redact_serial_but_not_barcode():
    raw = {
        "Lenovo_Battery": {
            "BarCode": "1ZJTD22C81D",
            "SerialNumber": "PF3KCETX",
            "CycleCount": 333,
        }
    }
    hidden = redact_raw(raw, reveal=False)
    assert hidden["Lenovo_Battery"]["BarCode"] == "1ZJTD22C81D"
    assert hidden["Lenovo_Battery"]["SerialNumber"] == "••••CETX"
    assert hidden["Lenovo_Battery"]["CycleCount"] == 333


def test_redact_nested_wmi_row_lists_and_normalized_keys():
    raw = {
        "BatteryStaticData": [
            {"SerialNumber": "BATTERY-SECRET-1234", "DesignedCapacity": 50000},
            {"serial_number": "SECOND-SECRET-5678"},
        ]
    }
    hidden = redact_raw(raw, reveal=False)
    assert hidden["BatteryStaticData"][0]["SerialNumber"] != "BATTERY-SECRET-1234"
    assert hidden["BatteryStaticData"][1]["serial_number"] != "SECOND-SECRET-5678"
    assert hidden["BatteryStaticData"][0]["DesignedCapacity"] == 50000


def test_reveal_returns_a_nested_copy():
    raw = {"rows": [{"SerialNumber": "VISIBLE"}]}
    revealed = redact_raw(raw, reveal=True)
    assert revealed == raw
    assert revealed is not raw
    assert revealed["rows"] is not raw["rows"]


def test_redaction_preserves_zero_false_and_empty_scalar_values():
    raw = {"Rate": 0, "Charging": False, "Missing": None, "Text": "", "Rows": []}
    assert redact_raw(raw, reveal=False) == raw
    assert redact_raw(raw, reveal=True) == raw
