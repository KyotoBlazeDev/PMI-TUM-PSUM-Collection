from psum.models.battery import example_battery, unavailable_battery
from psum.ui.teletext import footer_page, page_lines


def test_teletext_footer_clicks_are_clamped_to_valid_pages():
    assert footer_page(-20, 800) == 100
    assert footer_page(0, 800) == 100
    assert footer_page(399, 800) == 101
    assert footer_page(400, 800) == 102
    assert footer_page(800, 800) == 103
    assert footer_page(900, 800) == 103


def test_teletext_reads_existing_snapshot():
    battery = example_battery()
    snapshot = {"battery": battery, "batteries": [battery]}
    assert "Charge               90%" in page_lines(100, snapshot)
    assert "Capacity health      100%" in page_lines(102, snapshot)


def test_teletext_preserves_unavailable_values():
    snapshot = {"battery": unavailable_battery(), "batteries": []}
    assert "Charge               --" in page_lines(100, snapshot)


def test_teletext_preserves_uncertain_capacity_health():
    battery = example_battery()
    battery.remaining_capacity_wh = 80
    battery.remaining_percentage = 50
    lines = page_lines(102, {"battery": battery, "batteries": [battery]})
    assert "Capacity health      --" in lines
    assert "Assessment           UNCERTAIN" in lines


def test_teletext_messages_include_wrapped_temperature_warning():
    battery = example_battery()
    battery.status = "Charging suspended: thermal protection"
    battery.temperature_c = 47.0
    battery.temperature_from_windows = True
    lines = page_lines(103, {"battery": battery, "batteries": [battery]})
    assert "Battery temperature elevated (PSUM" in lines
    assert "advisory threshold: 45 °C; not a" in lines
    assert "alone does not confirm thermal" in lines
