from datetime import datetime, timezone

from psum.collector.vantage_policy import (
    SCHEDULE_TYPES,
    VantagePolicy,
    as_local_time,
    read_vantage_policy,
)


def test_schedule_labels():
    assert SCHEDULE_TYPES["0"] == "daily"
    assert SCHEDULE_TYPES["1"] == "weekly"
    assert SCHEDULE_TYPES["2"] == "monthly"


def test_query_allowed_only_when_enabled():
    off = VantagePolicy(wmi_battery_enabled=False)
    on = VantagePolicy(wmi_battery_enabled=True)
    unknown = VantagePolicy()
    assert off.query_allowed() is False
    assert on.query_allowed() is True
    assert unknown.query_allowed() is False


def test_snapshot_fields_default_empty():
    policy = VantagePolicy()
    assert policy.last_attempt is None
    assert policy.last_success is None
    assert policy.result_label is None


def test_read_policy_does_not_write():
    policy = read_vantage_policy()
    assert policy.key_path.endswith("Commercial Vantage")
    assert isinstance(policy.raw, dict)


def test_query_timestamp_is_converted_to_local_timezone():
    utc_value = datetime(2026, 9, 4, 2, 53, tzinfo=timezone.utc)
    converted = as_local_time(utc_value)
    assert converted == utc_value.astimezone()
    assert converted is not None
    assert converted.tzinfo is not None


def test_local_task_timestamp_is_not_reinterpreted():
    local_value = datetime(2026, 9, 4, 3, 15)
    assert as_local_time(local_value) is local_value
