import pandas as pd

from scripts.audit_multisource_pit_readiness import audit_panel, _source_blockers


def test_forecast_panel_with_missing_vintage_metadata_is_blocked():
    frame = pd.DataFrame(
        {
            "retrieved_at_utc": [None, None],
            "available_at_utc": [None, None],
            "availability_verified": [False, False],
            "model_run_id": [None, None],
            "point_in_time_eligible": [False, False],
        }
    )
    result = audit_panel("cams_forecast", frame, "CAMS_GLOBAL_FORECAST")
    assert result["pit_ready_rows"] == 0
    assert result["retrieved_at_present_rows"] == 0
    assert (
        "response_bound_model_run_id_missing_for_some_or_all_rows" in result["blockers"]
    )


def test_eac4_reanalysis_is_never_operational_pit_predictor():
    frame = pd.DataFrame(
        {
            "availability_verified": [False, False],
            "point_in_time_eligible": [False, False],
        }
    )
    blockers = _source_blockers("CAMS_EAC4_REANALYSIS", frame)
    assert "retrospective_reanalysis_not_operational_forecast_vintage" in blockers


def test_openaq_station_is_blocked_without_retrieval_and_sensor_approval():
    frame = pd.DataFrame(
        {
            "retrieved_at_utc": [None],
            "availability_verified": [False],
        }
    )
    result = audit_panel("openaq", frame, "OPENAQ_STATION")
    assert result["pit_ready_rows"] == 0
    assert "station_sensor_and_coordinate_qa_not_approved" in result["blockers"]
    assert (
        "station_point_support_not_national_governorate_support" in result["blockers"]
    )


def test_exact_metadata_presence_does_not_auto_approve_open_meteo():
    frame = pd.DataFrame(
        {
            "retrieved_at_utc": ["2026-12-10T10:00:00Z"],
            "available_at_utc": ["2026-12-10T09:00:00Z"],
            "availability_verified": [True],
            "model_run_id": ["run-1"],
            "point_in_time_eligible": [True],
        }
    )
    result = audit_panel("openmeteo", frame, "OPEN_METEO_AIR_QUALITY")
    assert result["pit_ready_rows"] == 0
    assert (
        "current_archive_does_not_bind_model_metadata_to_exact_response"
        in result["blockers"]
    )
