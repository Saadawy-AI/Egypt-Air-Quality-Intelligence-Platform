"""Fail-closed OpenAQ sensor readiness assessment from frozen local evidence.

This is an audit/decision-support module. It never approves a sensor for labels,
never infers calibration, and never promotes station points to area-wide labels.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import pandas as pd


PM_POLLUTANTS = {"PM25", "PM2.5", "PM2_5", "PM10"}


def utc_instant(value: Any) -> pd.Timestamp | None:
    """Parse an explicit event-time value as UTC; return None when unusable."""
    if value is None or (not isinstance(value, (dict, list)) and pd.isna(value)):
        return None
    if isinstance(value, dict):
        value = value.get("utc")
    parsed = pd.to_datetime(value, utc=True, errors="coerce")
    return None if pd.isna(parsed) else parsed


def temporal_profile(frame: pd.DataFrame) -> dict[str, Any]:
    """Describe event-time spacing without claiming a sampling-rate guarantee."""
    if frame.empty or "valid_time_utc" not in frame.columns:
        return {
            "source_rows": int(len(frame)),
            "unique_event_timestamps": 0,
            "event_time_first_utc": None,
            "event_time_last_utc": None,
            "median_observed_gap_hours": None,
            "p95_observed_gap_hours": None,
            "max_observed_gap_hours": None,
            "gaps_over_24h": 0,
            "station_time_conflict_groups": 0,
        }

    times = pd.to_datetime(frame["valid_time_utc"], utc=True, errors="coerce").dropna()
    unique_times = times.drop_duplicates().sort_values()
    gaps = unique_times.diff().dropna().dt.total_seconds().div(3600.0)
    conflict_groups = 0
    if {"valid_time_utc", "value_standardized", "unit"}.issubset(frame.columns):
        grouped = frame.assign(
            _time=pd.to_datetime(frame["valid_time_utc"], utc=True, errors="coerce"),
            _value=pd.to_numeric(frame["value_standardized"], errors="coerce").round(8),
            _unit=frame["unit"].astype("string").str.strip().str.casefold(),
        ).dropna(subset=["_time"])
        grouped["_variant_key"] = (
            grouped["_value"].astype("string").fillna("<NA>")
            + "|"
            + grouped["_unit"].astype("string").fillna("<NA>")
        )
        variants = grouped.groupby("_time", dropna=False)["_variant_key"].nunique()
        conflict_groups = int((variants > 1).sum())

    return {
        "source_rows": int(len(frame)),
        "unique_event_timestamps": int(len(unique_times)),
        "event_time_first_utc": unique_times.min().isoformat()
        if not unique_times.empty
        else None,
        "event_time_last_utc": unique_times.max().isoformat()
        if not unique_times.empty
        else None,
        "median_observed_gap_hours": round(float(gaps.median()), 3)
        if not gaps.empty
        else None,
        "p95_observed_gap_hours": round(float(gaps.quantile(0.95)), 3)
        if not gaps.empty
        else None,
        "max_observed_gap_hours": round(float(gaps.max()), 3)
        if not gaps.empty
        else None,
        "gaps_over_24h": int((gaps > 24).sum()),
        "station_time_conflict_groups": conflict_groups,
    }


def classify_sensor(
    *,
    pollutant_code: str,
    is_monitor: bool,
    has_observations: bool,
    coordinate_axis_review_required: bool,
    provider_availability_verified: bool = False,
    sensor_quality_approved: bool = False,
    calibration_evidence_present: bool = False,
    independent_owner_approval: bool = False,
) -> dict[str, Any]:
    """Return non-promotional status and explicit approval requirements."""
    requirements = {
        "observations_present": bool(has_observations),
        "pollutant_is_pm25_or_pm10": str(pollutant_code).upper() in PM_POLLUTANTS,
        "monitor_flag_true_in_provider_metadata": bool(is_monitor),
        "coordinate_axis_review_resolved": not coordinate_axis_review_required,
        "sensor_quality_approved": bool(sensor_quality_approved),
        "calibration_evidence_present": bool(calibration_evidence_present),
        "independent_owner_approval": bool(independent_owner_approval),
        "provider_availability_verified": bool(provider_availability_verified),
    }
    blockers = [key for key, passed in requirements.items() if not passed]
    if coordinate_axis_review_required:
        decision = "HOLD_COORDINATE_AXIS_REVIEW"
    elif str(pollutant_code).upper() not in PM_POLLUTANTS:
        decision = "EXCLUDE_NON_PM_TARGET_SENSOR"
    elif not has_observations:
        decision = "BLOCKED_NO_MEASUREMENTS"
    elif not is_monitor:
        decision = "REFERENCE_ONLY_NON_MONITOR_SENSOR_QA_REQUIRED"
    else:
        decision = "BLOCKED_SENSOR_QUALITY_AND_CALIBRATION_APPROVAL"
    # This helper is a review gate, not a release authority.
    return {
        "decision": decision,
        "requirements": requirements,
        "blocking_requirements": blockers,
        "candidate_label_eligible": False,
        "operational_pit_predictor_eligible": False,
    }


def build_sensor_readiness_ledger(
    *,
    inventory_locations: list[dict[str, Any]],
    inventory_sensors: list[dict[str, Any]],
    historical_panel: pd.DataFrame,
    reference_view: pd.DataFrame,
    live_records: list[dict[str, Any]],
    coordinate_audit: pd.DataFrame,
    inventory_observed_at_utc: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build a per-sensor evidence ledger for Egypt OpenAQ PM and ancillary sensors."""
    location_by_id = {
        str(item.get("id")): item
        for item in inventory_locations
        if item.get("id") is not None
    }
    sensors_by_id = {
        str(item.get("sensor_id")): item
        for item in inventory_sensors
        if item.get("sensor_id") is not None
    }
    historical = historical_panel.copy()
    if not historical.empty:
        historical["station_id"] = historical["station_id"].astype(str)
    ref = reference_view.copy()
    if not ref.empty:
        ref["station_id"] = ref["station_id"].astype(str)
    coordinate = coordinate_audit.copy()
    if not coordinate.empty:
        coordinate["station_id"] = coordinate["station_id"].astype(str)
        coordinate["location_id"] = coordinate["location_id"].astype(str)

    live_by_sensor: dict[str, list[dict[str, Any]]] = {}
    for record in live_records:
        metadata = record.get("metadata") or {}
        sensor_id = metadata.get("sensor_id")
        if sensor_id is None:
            continue
        live_by_sensor.setdefault(str(sensor_id), []).append(record)

    inventory_observed_at = utc_instant(inventory_observed_at_utc)
    rows: list[dict[str, Any]] = []
    for sensor_id, sensor in sorted(sensors_by_id.items(), key=lambda item: item[0]):
        location_id = str(sensor.get("location_id"))
        location = location_by_id.get(location_id, {})
        pollutant = str(sensor.get("parameter_name") or "").upper()
        hist = historical.loc[historical["station_id"].eq(sensor_id)].copy()
        # Bronze has one variable row per Kafka event and may contain repeated
        # retrieval copies. Counts here are not interpreted as independent events.
        bronze_records = live_by_sensor.get(sensor_id, [])
        reference = ref.loc[ref["station_id"].eq(sensor_id)].copy()
        coordinate_rows = coordinate.loc[
            coordinate["station_id"].eq(sensor_id)
            & coordinate["location_id"].eq(location_id)
        ].copy()
        axis_review = bool(
            not coordinate_rows.empty
            and coordinate_rows["axis_order_diagnostic"]
            .astype(str)
            .str.contains("POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP", regex=False)
            .any()
        )
        hist_profile = temporal_profile(hist)
        ref_decisions = Counter(
            reference.get("decision", pd.Series(dtype=str)).astype(str)
        )
        live_pm = [
            record
            for record in bronze_records
            if str((record.get("data") or {}).get("pollutant") or "").upper()
            in {"PM25", "PM2.5", "PM2_5", "PM10"}
        ]
        live_times = [utc_instant(record.get("timestamp")) for record in live_pm]
        live_times = [instant for instant in live_times if instant is not None]
        latest_sensor_time = utc_instant(sensor.get("datetime_last"))
        latest_sensor_age_hours = (
            round(
                (inventory_observed_at - latest_sensor_time).total_seconds() / 3600.0, 3
            )
            if inventory_observed_at is not None and latest_sensor_time is not None
            else None
        )
        live_retrieval_times = [
            utc_instant(
                (record.get("metadata") or {}).get("http_response_received_at_utc")
            )
            for record in live_pm
        ]
        live_retrieval_times = [
            instant for instant in live_retrieval_times if instant is not None
        ]
        live_event_ages = [
            (retrieved - event).total_seconds() / 3600.0
            for record in live_pm
            for event, retrieved in [
                (
                    utc_instant(record.get("timestamp")),
                    utc_instant(
                        (record.get("metadata") or {}).get(
                            "http_response_received_at_utc"
                        )
                    ),
                )
            ]
            if event is not None and retrieved is not None
        ]
        monitor = bool(location.get("isMonitor", False))
        has_observations = bool(
            hist_profile["unique_event_timestamps"] or bronze_records
        )
        gate = classify_sensor(
            pollutant_code=pollutant,
            is_monitor=monitor,
            has_observations=has_observations,
            coordinate_axis_review_required=axis_review,
            provider_availability_verified=False,
        )
        coverage = (
            sensor.get("coverage") if isinstance(sensor.get("coverage"), dict) else {}
        )
        raw_percent_coverage = coverage.get("percentCoverage")
        try:
            raw_percent_coverage = (
                float(raw_percent_coverage)
                if raw_percent_coverage is not None
                else None
            )
        except (TypeError, ValueError):
            raw_percent_coverage = None
        location_license_list = location.get("licenses") or []
        licenses = sorted(
            {
                str(item.get("name"))
                for item in location_license_list
                if isinstance(item, dict) and item.get("name")
            }
        )
        instruments = sorted(
            {
                str(item.get("name"))
                for item in (location.get("instruments") or [])
                if isinstance(item, dict) and item.get("name")
            }
        )
        owner = location.get("owner") or {}
        provider = location.get("provider") or {}
        rows.append(
            {
                "sensor_id": sensor_id,
                "location_id": location_id,
                "location_name": location.get("name"),
                "parameter_name": sensor.get("parameter_name"),
                "parameter_display_name": sensor.get("parameter_display_name"),
                "unit": sensor.get("units"),
                "provider": provider.get("name"),
                "provider_id": provider.get("id"),
                "owner": owner.get("name"),
                "owner_id": owner.get("id"),
                "is_monitor": monitor,
                "is_mobile": bool(location.get("isMobile", False)),
                "instrument_names_json": __import__("json").dumps(
                    instruments, ensure_ascii=False
                ),
                "license_names_json": __import__("json").dumps(
                    licenses, ensure_ascii=False
                ),
                "inventory_first_event_utc": utc_instant(
                    sensor.get("datetime_first")
                ).isoformat()
                if utc_instant(sensor.get("datetime_first")) is not None
                else None,
                "inventory_last_event_utc": latest_sensor_time.isoformat()
                if latest_sensor_time is not None
                else None,
                "inventory_latest_event_age_hours": latest_sensor_age_hours,
                "inventory_latest_value": (sensor.get("latest") or {}).get("value")
                if isinstance(sensor.get("latest"), dict)
                else None,
                "catalogue_expected_interval": coverage.get("expectedInterval"),
                "catalogue_expected_count": coverage.get("expectedCount"),
                "catalogue_observed_count": coverage.get("observedCount"),
                "catalogue_percent_coverage_raw": raw_percent_coverage,
                "catalogue_percent_coverage_over_100": (
                    raw_percent_coverage > 100
                    if raw_percent_coverage is not None
                    else False
                ),
                "historical_station_rows": hist_profile["source_rows"],
                "historical_unique_event_timestamps": hist_profile[
                    "unique_event_timestamps"
                ],
                "historical_event_first_utc": hist_profile["event_time_first_utc"],
                "historical_event_last_utc": hist_profile["event_time_last_utc"],
                "historical_median_observed_gap_hours": hist_profile[
                    "median_observed_gap_hours"
                ],
                "historical_p95_observed_gap_hours": hist_profile[
                    "p95_observed_gap_hours"
                ],
                "historical_max_observed_gap_hours": hist_profile[
                    "max_observed_gap_hours"
                ],
                "historical_gaps_over_24h": hist_profile["gaps_over_24h"],
                "historical_station_time_conflict_groups": hist_profile[
                    "station_time_conflict_groups"
                ],
                "live_measurement_records_all_parameters": int(len(bronze_records)),
                "reference_event_groups": int(len(reference)),
                "reference_bronze_variable_rows": int(
                    reference["bronze_variable_rows"].sum()
                )
                if not reference.empty
                else 0,
                "reference_conflict_groups": int(
                    reference.get("decision", pd.Series(dtype=str))
                    .astype(str)
                    .eq("QUARANTINE_STATION_TIME_VALUE_CONFLICT")
                    .sum()
                ),
                "live_pm25_pm10_records": int(len(live_pm)),
                "live_pm_event_time_min_utc": min(live_times).isoformat()
                if live_times
                else None,
                "live_pm_event_time_max_utc": max(live_times).isoformat()
                if live_times
                else None,
                "live_pm_retrieval_time_max_utc": max(live_retrieval_times).isoformat()
                if live_retrieval_times
                else None,
                "live_pm_event_age_hours_max": round(max(live_event_ages), 3)
                if live_event_ages
                else None,
                "coordinate_axis_review_required": axis_review,
                "capmas_spatial_decision": (
                    str(coordinate_rows.iloc[0]["spatial_decision"])
                    if not coordinate_rows.empty
                    else "NO_SENSOR_LEVEL_CAPMAS_EVIDENCE"
                ),
                "reference_decision_counts_json": __import__("json").dumps(
                    dict(ref_decisions), ensure_ascii=False, sort_keys=True
                ),
                "decision": gate["decision"],
                "blocking_requirements_json": __import__("json").dumps(
                    gate["blocking_requirements"], ensure_ascii=False
                ),
                "candidate_label_eligible": False,
                "operational_pit_predictor_eligible": False,
            }
        )

    ledger = pd.DataFrame(rows)
    summary = {
        "status": "OPENAQ_SENSOR_READINESS_LEDGER_BUILT",
        "inventory_observed_at_utc": inventory_observed_at.isoformat()
        if inventory_observed_at is not None
        else None,
        "locations": int(len(location_by_id)),
        "sensors": int(len(ledger)),
        "pm25_sensors": int(
            ledger["parameter_name"].astype(str).str.lower().eq("pm25").sum()
        ),
        "pm10_sensors": int(
            ledger["parameter_name"].astype(str).str.lower().eq("pm10").sum()
        ),
        "pm25_sensors_with_observations": int(
            ledger.loc[
                ledger["parameter_name"].astype(str).str.lower().eq("pm25"),
                "historical_unique_event_timestamps",
            ]
            .gt(0)
            .sum()
        ),
        "pm25_sensors_without_observations": int(
            ledger.loc[
                ledger["parameter_name"].astype(str).str.lower().eq("pm25"),
                "historical_unique_event_timestamps",
            ]
            .eq(0)
            .sum()
        ),
        "pm25_sensors_with_live_pm_measurements": int(
            ledger.loc[
                ledger["parameter_name"].astype(str).str.lower().eq("pm25"),
                "live_pm25_pm10_records",
            ]
            .gt(0)
            .sum()
        ),
        "pm25_sensors_with_inventory_latest_over_24h_old": int(
            (
                ledger.loc[
                    ledger["parameter_name"].astype(str).str.lower().eq("pm25"),
                    "inventory_latest_event_age_hours",
                ]
                > 24
            ).sum()
        ),
        "sensors_with_catalogue_percent_coverage_over_100": int(
            ledger["catalogue_percent_coverage_over_100"].sum()
        ),
        "sensors_with_coordinate_axis_review": int(
            ledger["coordinate_axis_review_required"].sum()
        ),
        "sensor_quality_approved": 0,
        "calibration_evidence_present": 0,
        "independent_owner_approval": 0,
        "provider_availability_verified": 0,
        "candidate_labels_promoted": 0,
        "operational_pit_predictors_approved": 0,
        "decision_counts": {
            str(key): int(value)
            for key, value in ledger["decision"].value_counts().items()
        }
        if not ledger.empty
        else {},
        "source_policy": {
            "source_measurements_modified": False,
            "source_rows_deleted": 0,
            "sensor_qa_inferred": False,
            "calibration_inferred": False,
            "provider_availability_inferred": False,
            "label_eligibility_inferred": False,
        },
    }
    return ledger, summary
