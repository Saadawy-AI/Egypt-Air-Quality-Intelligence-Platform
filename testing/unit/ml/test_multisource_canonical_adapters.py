import pandas as pd

from scripts.build_multisource_canonical_adapters import adapt_record, _missing_required
from ml.evaluation.source_vintage_contract import validate_source_vintage_record


def test_adapter_preserves_missing_retrieval_and_does_not_infer_from_panel_hash():
    row = {
        "source_name": "CAMS",
        "source_product": "CAMS EAC4",
        "source_cohort_id": "cohort-1",
        "source_record_id": "row-1",
        "target_semantics": "reanalysis_pollutant_output",
        "record_role": "label",
        "valid_time_utc": pd.Timestamp("2024-01-01T00:00:00Z"),
        "retrieved_at_utc": pd.NaT,
        "available_at_utc": pd.NaT,
        "availability_verified": False,
        "spatial_support_type": "governorate_aggregate",
        "value_standardized": 12.0,
        "unit": "ug/m3",
        "quality_status": "research_only",
        "manifest_sha256": "a" * 64,
        "source_artifact_sha256": "b" * 64,
    }
    record = adapt_record(row, "eac4_reanalysis_targets", "c" * 64)
    assert record["retrieved_at_utc"] is None
    assert record["available_at_utc"] is None
    assert record["lineage"]["raw_sha256"] is None
    assert record["source_artifact_sha256"] == "b" * 64
    assert record["lineage"]["panel_sha256"] == "c" * 64
    assert "retrieved_at_utc" in _missing_required(record)


def test_eac4_reanalysis_row_stays_research_track_and_is_not_pit_promoted():
    row = {
        "source_name": "CAMS",
        "source_product": "CAMS EAC4",
        "source_cohort_id": "cohort-1",
        "source_record_id": "row-1",
        "target_semantics": "reanalysis_pollutant_output",
        "record_role": "label",
        "valid_time_utc": "2024-01-01T00:00:00Z",
        "retrieved_at_utc": None,
        "spatial_support_type": "governorate_aggregate",
        "value_standardized": 12.0,
        "unit": "ug/m3",
        "quality_status": "research_only",
        "manifest_sha256": "a" * 64,
        "source_artifact_sha256": "b" * 64,
    }
    record = adapt_record(row, "eac4_reanalysis_targets", "c" * 64)
    try:
        validate_source_vintage_record(record, modeling_track="reanalysis_research")
    except ValueError as exc:
        assert "retrieved_at_utc is required" in str(exc)
    else:
        raise AssertionError("missing retrieval timestamp must fail closed")


def test_openaq_station_record_retains_station_point_and_missing_retrieval():
    row = {
        "source_name": "OpenAQ",
        "source_product": "OpenAQ station observation",
        "source_cohort_id": "openaq-v2",
        "source_record_id": "station-row",
        "target_semantics": "station_observation",
        "record_role": "label",
        "station_id": "sensor-1",
        "pollutant_code": "PM25",
        "interval": "01:00:00",
        "valid_time_utc": "2026-01-01T00:00:00Z",
        "retrieved_at_utc": None,
        "spatial_support_type": "station_point",
        "value_standardized": 20.0,
        "unit": "ug/m3",
        "quality_status": "requires_sensor_qa",
        "manifest_sha256": "a" * 64,
        "source_artifact_sha256": "b" * 64,
    }
    record = adapt_record(row, "openaq_station_pm25", "c" * 64)
    assert record["spatial_support_type"] == "station_point"
    assert record["station_id"] == "sensor-1"
    assert record["averaging_period"] == "01:00:00"
    assert record["retrieved_at_utc"] is None
    assert "retrieved_at_utc" in _missing_required(record)


def test_forecast_adapter_does_not_invent_run_id_or_response_time():
    row = {
        "source_name": "CAMS",
        "source_product": "CAMS Global Forecast",
        "source_cohort_id": "forecast-v1",
        "source_record_id": "forecast-row",
        "target_semantics": "forecast_pollutant_output",
        "record_role": "reference",
        "model_code": "cams_global",
        "model_run_id": None,
        "forecast_initialization_utc": pd.Timestamp("2026-11-10T00:00:00Z"),
        "forecast_lead_hours": 24,
        "valid_time_utc": pd.Timestamp("2026-11-11T00:00:00Z"),
        "retrieved_at_utc": pd.NaT,
        "available_at_utc": pd.NaT,
        "spatial_support_type": "governorate_aggregate",
        "pollutant_code": "PM25",
        "value_standardized": 30.0,
        "unit": "ug/m3",
        "quality_status": "research_only",
        "manifest_sha256": "a" * 64,
        "source_artifact_sha256": "b" * 64,
    }
    record = adapt_record(row, "cams_global_forecast", "c" * 64)
    assert record["model_run_id"] is None
    assert record["retrieved_at_utc"] is None
    assert record["forecast_lead_hours"] == 24
    assert "retrieved_at_utc" in _missing_required(record)
