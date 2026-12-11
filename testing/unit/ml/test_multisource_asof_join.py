import pandas as pd

from ml.evaluation.multisource_asof_join import (
    build_asof_feature_join,
    qualify_asof_predictors,
)


def predictor(**overrides):
    row = {
        "governorate_code": "01",
        "prediction_origin_utc": "2026-12-10T00:00:00Z",
        "valid_time_utc": "2026-12-11T00:00:00Z",
        "available_at_utc": "2026-12-09T22:00:00Z",
        "availability_verified": True,
        "target_semantics": "forecast_weather_output",
        "record_role": "predictor",
        "source_cohort_id": "cohort-a",
        "source_record_id": "source-row-1",
        "feature_code": "temperature_2m",
        "value": 18.5,
        "unit": "degC",
        "spatial_support_type": "governorate_aggregate",
        "quality_status": "qualified",
        "model_run_id": "response-bound-run-1",
        "forecast_initialization_utc": "2026-12-10T00:00:00Z",
        "forecast_lead_hours": 24,
    }
    row.update(overrides)
    return row


def target():
    return pd.DataFrame(
        [
            {
                "target_id": "target-1",
                "governorate_code": "01",
                "prediction_origin_utc": "2026-12-10T00:00:00Z",
                "target_valid_time_utc": "2026-12-11T00:00:00Z",
                "spatial_support_type": "governorate_aggregate",
            }
        ]
    )


def test_valid_response_bound_forecast_predictor_joins_exact_origin_and_valid_time():
    accepted, rejected = qualify_asof_predictors(pd.DataFrame([predictor()]))
    assert len(accepted) == 1
    assert rejected.empty
    joined, rejected = build_asof_feature_join(target(), pd.DataFrame([predictor()]))
    assert len(joined) == 1
    assert joined.iloc[0]["target_id"] == "target-1"
    assert joined.iloc[0]["feature_code"] == "temperature_2m"
    assert rejected.empty


def test_feature_published_after_origin_is_rejected():
    accepted, rejected = qualify_asof_predictors(
        pd.DataFrame([predictor(available_at_utc="2026-12-10T00:01:00Z")])
    )
    assert accepted.empty
    assert (
        "provider_available_after_prediction_origin"
        in (rejected.iloc[0]["asof_rejection_reasons"])
    )


def test_unverified_or_unbound_forecast_is_rejected():
    accepted, rejected = qualify_asof_predictors(
        pd.DataFrame([predictor(availability_verified=False, model_run_id=None)])
    )
    assert accepted.empty
    reasons = rejected.iloc[0]["asof_rejection_reasons"]
    assert "availability_not_verified" in reasons
    assert "response_bound_model_run_id_missing" in reasons


def test_reanalysis_cannot_enter_operational_asof_join():
    accepted, rejected = qualify_asof_predictors(
        pd.DataFrame(
            [predictor(target_semantics="reanalysis_weather_output", model_run_id=None)]
        )
    )
    assert accepted.empty
    assert (
        "predictor_semantics_not_operationally_allowed"
        in (rejected.iloc[0]["asof_rejection_reasons"])
    )


def test_future_forecast_initialization_and_inconsistent_lead_are_rejected():
    accepted, rejected = qualify_asof_predictors(
        pd.DataFrame(
            [
                predictor(
                    forecast_initialization_utc="2026-12-10T01:00:00Z",
                    forecast_lead_hours=24,
                )
            ]
        )
    )
    assert accepted.empty
    reasons = rejected.iloc[0]["asof_rejection_reasons"]
    assert "forecast_initialization_after_origin" in reasons
    assert "forecast_lead_inconsistent_with_timestamps" in reasons


def test_station_point_predictor_is_not_mixed_into_governorate_aggregate():
    accepted, rejected = qualify_asof_predictors(
        pd.DataFrame([predictor(spatial_support_type="station_point")])
    )
    assert accepted.empty
    assert (
        "spatial_support_not_governorate_aggregate"
        in (rejected.iloc[0]["asof_rejection_reasons"])
    )


def test_duplicate_source_feature_grain_is_quarantined():
    accepted, rejected = qualify_asof_predictors(
        pd.DataFrame(
            [
                predictor(source_record_id="one"),
                predictor(source_record_id="two"),
            ]
        )
    )
    assert accepted.empty
    assert len(rejected) == 2
    assert all(
        "duplicate_source_feature_grain" in reasons
        for reasons in rejected["asof_rejection_reasons"]
    )


def test_join_does_not_cross_join_different_issue_times():
    joined, rejected = build_asof_feature_join(
        target(),
        pd.DataFrame([predictor(prediction_origin_utc="2026-12-09T00:00:00Z")]),
    )
    assert joined.empty
    assert len(rejected) == 1
    assert (
        "provider_available_after_prediction_origin"
        in (rejected.iloc[0]["asof_rejection_reasons"])
    )
