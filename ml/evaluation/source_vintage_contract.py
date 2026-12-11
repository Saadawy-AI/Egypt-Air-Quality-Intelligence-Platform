"""Canonical EAQI multi-source row contract and point-in-time eligibility gates.

This module validates one source-vintage row. It does not load data, train models,
query Databricks, or authorize production use.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Mapping

TARGET_SEMANTICS = {
    "station_observation",
    "reanalysis_pollutant_output",
    "reanalysis_weather_output",
    "reanalysis_aerosol_output",
    "reanalysis_trace_gas_output",
    "forecast_pollutant_output",
    "forecast_weather_output",
    "analysis_pollutant_output",
    "analysis_weather_output",
    "derived_index",
    "derived_feature",
}
RECORD_ROLES = {"predictor", "label", "reference"}
SPATIAL_SUPPORT = {
    "station_point",
    "grid_cell",
    "governorate_aggregate",
    "provider_location_point",
    "derived",
}
MODELING_TRACKS = {
    "operational_forecast",
    "observation_supervised",
    "reanalysis_research",
    "forecast_emulation_research",
    "diagnostic_only",
}
OPERATIONAL_PREDICTOR_SEMANTICS = {
    "station_observation",
    "forecast_pollutant_output",
    "forecast_weather_output",
    "derived_feature",
}


def _utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone offset")
    return parsed.astimezone(timezone.utc)


def operational_predictor_eligibility(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return a fail-closed as-of eligibility decision for an operational feature."""
    reasons: list[str] = []
    if record.get("record_role") != "predictor":
        reasons.append("record_role must be predictor")
    semantics = record.get("target_semantics")
    if semantics not in OPERATIONAL_PREDICTOR_SEMANTICS:
        reasons.append(f"target_semantics {semantics!r} is not allowed operationally")

    if record.get("availability_verified") is not True:
        reasons.append("provider/observation availability is not verified")
    if not record.get("available_at_utc"):
        reasons.append("available_at_utc is missing")
    if not record.get("prediction_origin_utc"):
        reasons.append("prediction_origin_utc is missing")

    try:
        origin = _utc(record.get("prediction_origin_utc"), "prediction_origin_utc")
    except ValueError:
        origin = None
    try:
        available = _utc(record.get("available_at_utc"), "available_at_utc")
    except ValueError:
        available = None

    if origin is not None and available is not None and available > origin:
        reasons.append("feature availability is later than prediction origin")

    if semantics == "station_observation":
        if not record.get("station_id"):
            reasons.append("station_id is required for station predictors")
        try:
            valid_time = _utc(record.get("valid_time_utc"), "valid_time_utc")
        except ValueError:
            valid_time = None
        if origin is not None and valid_time is not None and valid_time > origin:
            reasons.append(
                "station observation valid time is later than prediction origin"
            )

    if semantics in {"forecast_pollutant_output", "forecast_weather_output"}:
        if not record.get("model_code"):
            reasons.append("model_code is required for forecast predictors")
        if not record.get("model_run_id"):
            reasons.append(
                "response-bound model_run_id is required for forecast predictors"
            )
        try:
            initialization = _utc(
                record.get("forecast_initialization_utc"),
                "forecast_initialization_utc",
            )
        except ValueError:
            initialization = None
        try:
            valid_time = _utc(record.get("valid_time_utc"), "valid_time_utc")
        except ValueError:
            valid_time = None
        lead = record.get("forecast_lead_hours")
        if isinstance(lead, bool) or not isinstance(lead, (int, float)) or lead < 0:
            reasons.append("forecast_lead_hours must be a non-negative number")
        elif initialization is not None and valid_time is not None:
            actual_lead = (valid_time - initialization).total_seconds() / 3600
            if not math.isclose(actual_lead, float(lead), abs_tol=1e-6):
                reasons.append(
                    "forecast_lead_hours does not match valid_time minus initialization"
                )
        if (
            origin is not None
            and initialization is not None
            and initialization > origin
        ):
            reasons.append("forecast initialization is later than prediction origin")
        if origin is not None and valid_time is not None and valid_time < origin:
            reasons.append("forecast valid time is earlier than prediction origin")

    return {
        "eligible": not reasons,
        "status": "PIT_ELIGIBLE" if not reasons else "PIT_BLOCKED",
        "reasons": reasons,
    }


def validate_source_vintage_record(
    record: Mapping[str, Any],
    *,
    modeling_track: str = "diagnostic_only",
) -> dict[str, Any]:
    """Validate canonical source semantics, lineage and track-specific target rules."""
    if not isinstance(record, Mapping):
        raise TypeError("record must be a mapping")
    if modeling_track not in MODELING_TRACKS:
        raise ValueError(f"unsupported modeling_track: {modeling_track}")

    errors: list[str] = []
    required = (
        "source_name",
        "source_product",
        "source_cohort_id",
        "source_record_id",
        "target_semantics",
        "record_role",
        "valid_time_utc",
        "retrieved_at_utc",
        "unit",
        "quality_status",
        "spatial_support_type",
        "value",
        "lineage",
    )
    for field in required:
        if record.get(field) is None or record.get(field) == "":
            errors.append(f"{field} is required")

    semantics = record.get("target_semantics")
    role = record.get("record_role")
    support = record.get("spatial_support_type")
    if semantics not in TARGET_SEMANTICS:
        errors.append(f"unsupported target_semantics: {semantics!r}")
    if role not in RECORD_ROLES:
        errors.append(f"unsupported record_role: {role!r}")
    if support not in SPATIAL_SUPPORT:
        errors.append(f"unsupported spatial_support_type: {support!r}")

    for field in ("valid_time_utc", "retrieved_at_utc"):
        if record.get(field) not in (None, ""):
            try:
                _utc(record[field], field)
            except ValueError as exc:
                errors.append(str(exc))

    value = record.get("value")
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        errors.append("value must be a finite numeric value")

    lineage = record.get("lineage")
    if not isinstance(lineage, Mapping):
        errors.append("lineage must be an object")
    else:
        for field in ("manifest_id", "raw_sha256", "transformation_version"):
            if not lineage.get(field):
                errors.append(f"lineage.{field} is required")
        raw_hash = lineage.get("raw_sha256")
        if raw_hash and (
            not isinstance(raw_hash, str)
            or len(raw_hash) != 64
            or any(char not in "0123456789abcdef" for char in raw_hash)
        ):
            errors.append("lineage.raw_sha256 must be lowercase SHA-256 hex")

    if semantics == "station_observation":
        for field in ("station_id", "pollutant_code", "averaging_period"):
            if not record.get(field):
                errors.append(f"{field} is required for station observations")
        if support != "station_point":
            errors.append("station observations require station_point spatial support")

    if semantics in {
        "reanalysis_pollutant_output",
        "reanalysis_weather_output",
        "reanalysis_aerosol_output",
        "reanalysis_trace_gas_output",
        "forecast_pollutant_output",
        "forecast_weather_output",
        "analysis_pollutant_output",
        "analysis_weather_output",
    } and not record.get("model_code"):
        errors.append("model_code is required for model-generated data")

    if semantics in {
        "reanalysis_pollutant_output",
        "forecast_pollutant_output",
        "analysis_pollutant_output",
    }:
        if not record.get("pollutant_code"):
            errors.append("pollutant_code is required for pollutant outputs")
    if semantics in {
        "reanalysis_weather_output",
        "reanalysis_aerosol_output",
        "reanalysis_trace_gas_output",
        "forecast_weather_output",
        "analysis_weather_output",
        "derived_feature",
    }:
        if not record.get("variable_code"):
            errors.append("variable_code is required for weather/features")

    if semantics in {"forecast_pollutant_output", "forecast_weather_output"}:
        for field in (
            "forecast_initialization_utc",
            "forecast_lead_hours",
            "model_run_id",
        ):
            if record.get(field) is None:
                errors.append(f"{field} is required for forecast vintages")
        try:
            initialization = _utc(
                record.get("forecast_initialization_utc"),
                "forecast_initialization_utc",
            )
            valid_time = _utc(record.get("valid_time_utc"), "valid_time_utc")
        except ValueError as exc:
            errors.append(str(exc))
        else:
            lead = record.get("forecast_lead_hours")
            if (
                isinstance(lead, bool)
                or not isinstance(lead, (int, float))
                or lead < 0
                or not math.isclose(
                    (valid_time - initialization).total_seconds() / 3600,
                    float(lead),
                    abs_tol=1e-6,
                )
            ):
                errors.append(
                    "forecast_lead_hours must equal valid_time_utc minus forecast_initialization_utc"
                )

    if semantics == "derived_index" and not record.get("formula_version"):
        errors.append("formula_version is required for derived_index records")

    if modeling_track == "operational_forecast":
        if role == "label" and semantics != "station_observation":
            errors.append(
                "operational forecast labels must be independent station_observation records"
            )
        if role == "predictor":
            eligibility = operational_predictor_eligibility(record)
            errors.extend(eligibility["reasons"])
    elif modeling_track == "observation_supervised":
        if role == "label" and semantics != "station_observation":
            errors.append(
                "observation_supervised labels must be station_observation records"
            )
    elif modeling_track == "reanalysis_research":
        if role == "label" and semantics != "reanalysis_pollutant_output":
            errors.append(
                "reanalysis_research labels must be reanalysis_pollutant_output records"
            )
    elif modeling_track == "forecast_emulation_research":
        if role == "label" and semantics != "forecast_pollutant_output":
            errors.append(
                "forecast_emulation_research labels must be forecast_pollutant_output records"
            )

    if errors:
        raise ValueError("Invalid source-vintage record: " + "; ".join(errors))

    normalized = dict(record)
    normalized["lineage"] = dict(lineage) if isinstance(lineage, Mapping) else lineage
    if role == "predictor" and modeling_track == "operational_forecast":
        normalized["operational_eligibility"] = operational_predictor_eligibility(
            record
        )
    return normalized
