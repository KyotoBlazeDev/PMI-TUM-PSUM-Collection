from datetime import date

from psum.analysis.warranty import (
    adp_agreement_url,
    parse_warranty_date,
    parse_warranty_datetime,
    warranty_remaining_label,
)


def test_parses_compact_and_wmi_dates():
    assert parse_warranty_date("20271231") == date(2027, 12, 31)
    assert parse_warranty_date("20271231000000.000000+000") == date(2027, 12, 31)
    assert parse_warranty_date("14/02/2025 00:00:00") == date(2025, 2, 14)
    parsed = parse_warranty_datetime("05/09/2026 15:11:13")
    assert parsed is not None
    assert (parsed.month, parsed.day, parsed.hour) == (9, 5, 15)


def test_remaining_warranty_includes_days_and_end_date():
    assert warranty_remaining_label("2027-01-11", today=date(2027, 1, 1)) == (
        "10 days remaining (until 11 Jan 2027)"
    )


def test_warranty_expiring_today():
    assert warranty_remaining_label("2027-01-01", today=date(2027, 1, 1)) == (
        "Expires today (01 Jan 2027)"
    )


def test_expired_warranty_reports_elapsed_days():
    assert warranty_remaining_label("2026-12-30", today=date(2027, 1, 1)) == (
        "Expired 2 days ago (30 Dec 2026)"
    )


def test_unrecognized_date_has_no_derived_status():
    assert warranty_remaining_label("Unavailable") is None


def test_adp_normalizes_regional_lenovo_agreement_link():
    url = "https://support.lenovo.com/id/id/solutions/ht503492"
    assert adp_agreement_url(
        "3Y Accidental Damage Protection",
        f"Carbon emission offset is included in ADP. {url}",
    ) == "https://support.lenovo.com/solutions/ht503492"


def test_non_adp_warranty_does_not_get_agreement_note():
    assert adp_agreement_url(
        "3Y Premier Support",
        "See https://support.lenovo.com/id/id/solutions/ht503492",
    ) is None
