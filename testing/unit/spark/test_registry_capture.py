from datetime import datetime, timedelta, timezone

import pytest

from spark.silver.registry_capture import _spark_row_to_registry_mapping


class FakeSparkRow:
    def __init__(self, values):
        self.values = values

    def asDict(self, recursive=True):
        return dict(self.values)


def test_spark_naive_timestamp_is_interpreted_as_utc():
    row = FakeSparkRow({"event_time": datetime(2026, 12, 8, 8, 30)})
    result = _spark_row_to_registry_mapping(row)
    assert result["event_time"].tzinfo == timezone.utc
    assert result["event_time"].isoformat() == "2026-12-08T08:30:00+00:00"


def test_spark_aware_timestamp_is_normalized_to_utc():
    plus_two = timezone(timedelta(hours=2))
    row = {"event_time": datetime(2026, 12, 8, 10, 30, tzinfo=plus_two)}
    result = _spark_row_to_registry_mapping(row)
    assert result["event_time"].isoformat() == "2026-12-08T08:30:00+00:00"


def test_spark_registry_mapping_rejects_missing_timestamp():
    with pytest.raises(ValueError, match="event_time must be a datetime"):
        _spark_row_to_registry_mapping({"event_time": None})
