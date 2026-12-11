from psum.collector.fortemedia_events import EVENT_DESCRIPTIONS, event_description


def test_documented_guard_event_ids_have_descriptions():
    assert EVENT_DESCRIPTIONS == {
        1000: "Guard installed",
        1001: "Scheduled tasks removed",
        1100: "FMAPOService re-enabled",
        1101: "Running service stopped",
        1102: "Service disabled",
        1200: "Fortemedia driver-package set changed",
        1300: "Enforcement failure",
    }


def test_unknown_guard_event_has_safe_fallback():
    assert event_description(9999) == "Fortemedia Guard event"


def test_nonpositive_limit_does_not_import_or_access_windows_event_log():
    from psum.collector.fortemedia_events import read_fortemedia_guard_events

    assert read_fortemedia_guard_events(0) == []
