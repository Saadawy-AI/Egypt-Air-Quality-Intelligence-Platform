from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from streamlit.forecast_dashboard import (
    filter_forecast_records,
    load_published_forecast_snapshot,
)

GOVERNORATES = [
    f"{code:02d}"
    for code in (
        1,
        2,
        3,
        4,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        21,
        22,
        23,
        24,
        25,
        26,
        27,
        28,
        29,
        31,
        32,
        33,
        34,
        35,
    )
]


def _records(forecast_date: str = "2026-12-11") -> list[dict]:
    rows = []
    for code in GOVERNORATES:
        for period in ("MORNING", "MIDDAY", "EVENING_NIGHT"):
            for pollutant in ("PM25", "PM10"):
                rows.append(
                    {
                        "governorate_code": code,
                        "forecast_date": forecast_date,
                        "period_code": period,
                        "pollutant": pollutant,
                        "prediction": 25.0,
                        "unit": "ug/m3",
                        "source_freshness_minutes": 45,
                        "native_period_coverage_verified": True,
                        "source_cohorts": ["open_meteo_cams_global"],
                        "source_model_run_ids": [],
                        "source_response_hashes": ["a" * 64],
                        "quality_status": "PASS",
                        "forecast_batch_id": "batch-001",
                        "forecast_origin_utc": "2026-12-10T00:00:00Z",
                        "generated_at_utc": "2026-12-10T04:00:00Z",
                        "model_version": "candidate-v1",
                        "data_snapshot_id": "snapshot-001",
                        "target_semantics": "provider_forecast_output",
                    }
                )
    return rows


def _write_snapshot(tmp_path, *, records=None, **overrides):
    payload = {
        "validation_status": "passed",
        "publication_status": "PUBLISHED",
        "production_release_status": "APPROVED",
        "production_release_approval_id": "prod-release-2026-001",
        "production_release_approval_sha256": "a" * 64,
        "production_release_approval_scope": {
            "forecast_batch_id": "batch-001",
            "forecast_origin_utc": "2026-12-10T00:00:00Z",
            "generated_at_utc": "2026-12-10T04:00:00Z",
            "model_version": "candidate-v1",
            "data_snapshot_id": "snapshot-001",
            "target_semantics": "provider_forecast_output",
        },
        "forecast_batch_id": "batch-001",
        "forecast_origin_utc": "2026-12-10T00:00:00Z",
        "generated_at_utc": "2026-12-10T04:00:00Z",
        "model_version": "candidate-v1",
        "data_snapshot_id": "snapshot-001",
        "target_semantics": "provider_forecast_output",
        "max_source_age_minutes": 360,
        "governorate_codes": GOVERNORATES,
        "records": records if records is not None else _records(),
        **overrides,
    }
    path = tmp_path / "forecast_snapshot.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_only_complete_dates_are_selectable(tmp_path):
    path = _write_snapshot(tmp_path)
    result = load_published_forecast_snapshot(path, local_now="2026-12-10")
    assert result.available_dates == ("2026-12-11",)
    assert result.report.expected_rows == 810
    assert result.report.valid_unique_rows == 162
    assert result.report.horizon_complete is False


def test_missing_record_makes_its_date_unselectable(tmp_path):
    rows = _records()
    rows.pop()
    path = _write_snapshot(tmp_path, records=rows)
    result = load_published_forecast_snapshot(path, local_now="2026-12-10")
    assert result.available_dates == ()
    assert result.report.incomplete_dates[0] == "2026-12-11"


def test_non_published_snapshot_is_rejected(tmp_path):
    path = _write_snapshot(tmp_path, publication_status="RESEARCH_ONLY")
    with pytest.raises(ValueError, match="not separately approved and published"):
        load_published_forecast_snapshot(path, local_now="2026-12-10")


def test_unvalidated_snapshot_is_rejected(tmp_path):
    path = _write_snapshot(tmp_path, validation_status="failed")
    with pytest.raises(ValueError, match="has not passed"):
        load_published_forecast_snapshot(path, local_now="2026-12-10")


def test_duplicate_governorate_dimension_is_rejected(tmp_path):
    codes = list(GOVERNORATES)
    codes[-1] = codes[0]
    path = _write_snapshot(tmp_path, governorate_codes=codes)
    with pytest.raises(ValueError, match="duplicate governorate"):
        load_published_forecast_snapshot(path, local_now="2026-12-10")


def test_snapshot_with_unbound_release_approval_scope_is_rejected(tmp_path):
    path = _write_snapshot(
        tmp_path,
        production_release_approval_scope={
            "forecast_batch_id": "different-batch",
            "forecast_origin_utc": "2026-12-10T00:00:00Z",
            "generated_at_utc": "2026-12-10T04:00:00Z",
            "model_version": "candidate-v1",
            "data_snapshot_id": "snapshot-001",
            "target_semantics": "provider_forecast_output",
        },
    )
    with pytest.raises(ValueError, match="Production approval scope mismatch"):
        load_published_forecast_snapshot(path, local_now="2026-12-10")


def test_old_forecast_rows_are_rejected_instead_of_shown_as_current(tmp_path):
    path = _write_snapshot(tmp_path, records=_records("2026-12-10"))
    with pytest.raises(ValueError, match="outside the current rolling"):
        load_published_forecast_snapshot(path, local_now="2026-12-10")


def test_mixed_model_versions_block_entire_batch(tmp_path):
    rows = _records()
    rows[-1]["model_version"] = "candidate-v2"
    path = _write_snapshot(tmp_path, records=rows)
    with pytest.raises(ValueError, match="do not match top-level snapshot metadata"):
        load_published_forecast_snapshot(path, local_now="2026-12-10")


def test_forecast_window_uses_cairo_local_calendar_date(tmp_path):
    rows = _records("2026-12-12")
    for row in rows:
        row["generated_at_utc"] = "2026-12-10T22:00:00Z"
    approval_scope = {
        "forecast_batch_id": "batch-001",
        "forecast_origin_utc": "2026-12-10T00:00:00Z",
        "generated_at_utc": "2026-12-10T22:00:00Z",
        "model_version": "candidate-v1",
        "data_snapshot_id": "snapshot-001",
        "target_semantics": "provider_forecast_output",
    }
    path = _write_snapshot(
        tmp_path,
        records=rows,
        generated_at_utc="2026-12-10T22:00:00Z",
        production_release_approval_scope=approval_scope,
    )
    now_utc = datetime(2026, 12, 10, 22, 30, tzinfo=timezone.utc)
    result = load_published_forecast_snapshot(path, local_now=now_utc)
    assert result.available_dates == ("2026-12-12",)


def test_filter_returns_selected_governorate_date_and_period_only(tmp_path):
    rows = _records()
    selected = filter_forecast_records(
        rows,
        governorate_code="1",
        forecast_date="2026-12-11",
        period_code="MIDDAY",
    )
    assert len(selected) == 2
    assert {row["pollutant"] for row in selected} == {"PM25", "PM10"}


def test_snapshot_without_separate_production_approval_is_rejected(tmp_path):
    path = _write_snapshot(
        tmp_path,
        production_release_status="PENDING",
        production_release_approval_id="",
    )
    with pytest.raises(ValueError, match="separate production release approval"):
        load_published_forecast_snapshot(path, local_now="2026-12-10")


def test_stale_source_makes_date_unselectable(tmp_path):
    rows = _records()
    for row in rows:
        row["source_freshness_minutes"] = 700
    path = _write_snapshot(tmp_path, records=rows)
    result = load_published_forecast_snapshot(path, local_now="2026-12-10")
    assert result.available_dates == ()
    assert "2026-12-11" in result.report.incomplete_dates
    assert result.report.missing_rows_by_date["2026-12-11"] == 162


def test_reanalysis_emulation_is_never_shown_as_operational_forecast(tmp_path):
    path = _write_snapshot(
        tmp_path,
        target_semantics="modeled_reanalysis_emulation",
        production_release_approval_scope={
            "forecast_batch_id": "batch-001",
            "forecast_origin_utc": "2026-12-10T00:00:00Z",
            "generated_at_utc": "2026-12-10T04:00:00Z",
            "model_version": "candidate-v1",
            "data_snapshot_id": "snapshot-001",
            "target_semantics": "modeled_reanalysis_emulation",
        },
    )
    with pytest.raises(
        ValueError, match="cannot be presented as an operational forecast"
    ):
        load_published_forecast_snapshot(path, local_now="2026-12-10")


def test_old_snapshot_plus_source_age_makes_forecast_unselectable(tmp_path):
    rows = _records("2026-12-12")
    path = _write_snapshot(tmp_path, records=rows)
    now_cairo = datetime.fromisoformat("2026-12-11T09:00:00+02:00")
    result = load_published_forecast_snapshot(path, local_now=now_cairo)
    assert result.available_dates == ()
    assert "2026-12-12" in result.report.incomplete_dates
