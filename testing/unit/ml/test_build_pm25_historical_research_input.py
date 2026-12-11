"""Tests for the local-only OpenAQ PM2.5 research-input builder."""

import json

from scripts.build_pm25_historical_research_input import build_research_frame


def _record(
    timestamp,
    value,
    *,
    location=10,
    sensor=20,
    governorate="Cairo",
    period_end=None,
    interval="01:00:00",
):
    return {
        "source": "openaq",
        "governorate": governorate,
        "timestamp": timestamp,
        "data": {"pollutant": "pm25", "value": value, "unit": "µg/m³"},
        "metadata": {
            "location_id": location,
            "sensor_id": sensor,
            "interval": interval,
            "datetime_to": period_end or timestamp,
        },
    }


def test_research_builder_collapses_exact_replays_and_aggregates_hourly(tmp_path):
    rows = [
        _record("2026-01-01T00:00:00Z", 10.0, sensor=20),
        _record("2026-01-01T00:00:00Z", 10.0, sensor=20),
        _record("2026-01-01T00:00:00Z", 20.0, sensor=21),
    ]
    path = tmp_path / "source.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")

    frame, summary = build_research_frame(path)

    assert len(frame) == 1
    assert frame.iloc[0]["average_value"] == 15.0
    assert frame.iloc[0]["measurement_count"] == 2
    assert summary["exact_duplicate_rows_removed"] == 1
    assert summary["conflicting_identity_rows_excluded"] == 0


def test_research_builder_excludes_conflicting_identity_variants(tmp_path):
    rows = [
        _record("2026-01-01T00:00:00Z", 10.0),
        _record("2026-01-01T00:00:00Z", 11.0),
        _record("2026-01-01T01:00:00Z", 12.0),
    ]
    path = tmp_path / "source.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")

    frame, summary = build_research_frame(path)

    assert len(frame) == 1
    assert frame.iloc[0]["average_value"] == 12.0
    assert summary["conflicting_identity_rows_excluded"] == 2


def test_research_builder_excludes_unknown_governorate_and_other_metrics(tmp_path):
    rows = [
        _record("2026-01-01T00:00:00Z", 10.0, governorate=None),
        {
            **_record("2026-01-01T01:00:00Z", 12.0),
            "data": {"pollutant": "pm10", "value": 12.0, "unit": "µg/m³"},
        },
        _record("2026-01-01T02:00:00Z", 13.0),
    ]
    path = tmp_path / "source.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")

    frame, summary = build_research_frame(path)

    assert len(frame) == 1
    assert summary["rejected"]["unknown_governorate"] == 1
    assert summary["rejected"]["non_openaq_or_non_pm25"] == 1
