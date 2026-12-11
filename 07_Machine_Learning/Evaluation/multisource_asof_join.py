"""Fail-closed as-of join for forecast-origin feature rows."""

from __future__ import annotations

import math

import pandas as pd

ALLOWED_PREDICTOR_SEMANTICS = {
    "forecast_pollutant_output",
    "forecast_weather_output",
    "derived_feature",
}
JOIN_KEYS = [
    "governorate_code",
    "prediction_origin_utc",
    "target_valid_time_utc",
]


def _utc_series(values: pd.Series, field: str) -> pd.Series:
    parsed = pd.to_datetime(values, utc=True, errors="coerce")
    if parsed.isna().any():
        raise ValueError(
            f"{field} contains missing or invalid timezone-aware timestamps"
        )
    return parsed


def qualify_asof_predictors(
    predictors: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return PIT-qualified predictors and rejected rows with explicit reasons."""
    required = {
        *JOIN_KEYS[:2],
        "valid_time_utc",
        "available_at_utc",
        "availability_verified",
        "target_semantics",
        "record_role",
        "source_cohort_id",
        "source_record_id",
        "feature_code",
        "value",
        "unit",
        "spatial_support_type",
        "quality_status",
    }
    missing = sorted(required - set(predictors.columns))
    if missing:
        raise ValueError(f"predictor frame missing required columns: {missing}")

    data = predictors.copy()
    data["prediction_origin_utc"] = pd.to_datetime(
        data["prediction_origin_utc"], utc=True, errors="coerce"
    )
    data["valid_time_utc"] = pd.to_datetime(
        data["valid_time_utc"], utc=True, errors="coerce"
    )
    data["available_at_utc"] = pd.to_datetime(
        data["available_at_utc"], utc=True, errors="coerce"
    )
    if "forecast_initialization_utc" in data:
        data["forecast_initialization_utc"] = pd.to_datetime(
            data["forecast_initialization_utc"], utc=True, errors="coerce"
        )
    data["value"] = pd.to_numeric(data["value"], errors="coerce")
    reasons: list[list[str]] = []
    for row in data.to_dict(orient="records"):
        row_reasons: list[str] = []
        if row.get("record_role") != "predictor":
            row_reasons.append("record_role_not_predictor")
        value = row.get("value")
        if value is None or pd.isna(value) or not math.isfinite(float(value)):
            row_reasons.append("feature_value_missing_or_non_finite")
        if not row.get("unit"):
            row_reasons.append("feature_unit_missing")
        if not row.get("quality_status"):
            row_reasons.append("feature_quality_status_missing")
        if row.get("target_semantics") not in ALLOWED_PREDICTOR_SEMANTICS:
            row_reasons.append("predictor_semantics_not_operationally_allowed")
        if (
            row.get("availability_verified") is not True
            and row.get("availability_verified") != 1
        ):
            row_reasons.append("availability_not_verified")
        origin = row.get("prediction_origin_utc")
        available = row.get("available_at_utc")
        valid_time = row.get("valid_time_utc")
        if pd.isna(origin):
            row_reasons.append("prediction_origin_missing_or_invalid")
        if pd.isna(available):
            row_reasons.append("provider_available_at_missing_or_invalid")
        elif not pd.isna(origin) and available > origin:
            row_reasons.append("provider_available_after_prediction_origin")
        if pd.isna(valid_time):
            row_reasons.append("valid_time_missing_or_invalid")
        elif not pd.isna(origin) and valid_time < origin:
            row_reasons.append("forecast_feature_valid_time_before_origin")
        if row.get("spatial_support_type") != "governorate_aggregate":
            row_reasons.append("spatial_support_not_governorate_aggregate")
        if row.get("target_semantics") in {
            "forecast_pollutant_output",
            "forecast_weather_output",
        }:
            if not row.get("model_run_id"):
                row_reasons.append("response_bound_model_run_id_missing")
            initialization = row.get("forecast_initialization_utc")
            if initialization is None or pd.isna(initialization):
                row_reasons.append("forecast_initialization_missing")
            elif not pd.isna(origin) and initialization > origin:
                row_reasons.append("forecast_initialization_after_origin")
            lead = row.get("forecast_lead_hours")
            if pd.isna(valid_time) or initialization is None or pd.isna(initialization):
                pass
            elif lead is None or pd.isna(lead):
                row_reasons.append("forecast_lead_missing")
            else:
                actual_lead = (valid_time - initialization).total_seconds() / 3600
                if abs(actual_lead - float(lead)) > 1e-6:
                    row_reasons.append("forecast_lead_inconsistent_with_timestamps")
        reasons.append(row_reasons)

    data["asof_rejection_reasons"] = reasons
    accepted = data.loc[data["asof_rejection_reasons"].map(len).eq(0)].copy()
    rejected = data.loc[data["asof_rejection_reasons"].map(len).gt(0)].copy()

    duplicate_key = [
        "governorate_code",
        "prediction_origin_utc",
        "valid_time_utc",
        "feature_code",
        "source_cohort_id",
    ]
    duplicate_mask = accepted.duplicated(duplicate_key, keep=False)
    if duplicate_mask.any():
        dup = accepted.loc[duplicate_mask].copy()
        dup["asof_rejection_reasons"] = dup["asof_rejection_reasons"].map(
            lambda current: current + ["duplicate_source_feature_grain"]
        )
        rejected = pd.concat([rejected, dup], ignore_index=True)
        accepted = accepted.loc[~duplicate_mask].copy()
    return accepted, rejected


def build_asof_feature_join(
    targets: pd.DataFrame,
    predictors: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Join only verified, available-by-origin forecast predictors to target origins.

    The output is long-form: one row per target/feature/source-vintage match.
    No interpolation, backward fill, or source substitution is performed.
    """
    required_targets = {*JOIN_KEYS, "target_id", "spatial_support_type"}
    missing = sorted(required_targets - set(targets.columns))
    if missing:
        raise ValueError(f"target frame missing required columns: {missing}")

    qualified, rejected = qualify_asof_predictors(predictors)
    target_frame = targets.copy()
    target_frame["prediction_origin_utc"] = _utc_series(
        target_frame["prediction_origin_utc"], "target.prediction_origin_utc"
    )
    target_frame["target_valid_time_utc"] = _utc_series(
        target_frame["target_valid_time_utc"], "target.target_valid_time_utc"
    )
    if target_frame["target_id"].duplicated().any():
        raise ValueError("target_id must be unique")
    if not target_frame["spatial_support_type"].eq("governorate_aggregate").all():
        raise ValueError("targets must use governorate_aggregate spatial support")

    qualified["prediction_origin_utc"] = _utc_series(
        qualified["prediction_origin_utc"], "predictor.prediction_origin_utc"
    )
    qualified["valid_time_utc"] = _utc_series(
        qualified["valid_time_utc"], "predictor.valid_time_utc"
    )
    qualified = qualified.rename(columns={"valid_time_utc": "target_valid_time_utc"})
    joined = target_frame.merge(
        qualified,
        on=JOIN_KEYS,
        how="inner",
        suffixes=("_target", "_feature"),
        validate="one_to_many",
    )
    return joined, rejected
