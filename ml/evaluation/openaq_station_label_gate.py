"""Fail-closed release gate for OpenAQ station-point research labels.

A passing decision only authorizes an explicitly approved station-point
research-validation use; it never creates an operational or national-area label.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone
from typing import Any


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ALLOWED_PM_POLLUTANTS = {"PM25", "PM2.5", "PM2_5", "PM10"}
ALLOWED_PM_UNITS = {"ug/m3", "µg/m3", "µg/m³"}


def _utc_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def _truth(value: Any) -> bool:
    return value is True


def evaluate_openaq_station_label_evidence(
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate one candidate station measurement and return explicit blockers.

    Inputs must contain already-reviewed evidence and approval references.
    Missing evidence is a blocker. Provider isMonitor=true, a polygon match,
    a current event, or exact HTTP lineage is never sufficient by itself.
    """
    if not isinstance(evidence, dict):
        raise TypeError("evidence must be a dictionary")

    blockers: list[str] = []
    checks: dict[str, bool] = {}

    pollutant = str(evidence.get("pollutant_code") or "").upper()
    checks["pm25_or_pm10_target"] = pollutant in ALLOWED_PM_POLLUTANTS

    try:
        numeric_value = float(evidence.get("value"))
    except (TypeError, ValueError):
        numeric_value = float("nan")
    checks["finite_non_negative_value"] = (
        math.isfinite(numeric_value) and numeric_value >= 0
    )

    unit = str(evidence.get("unit") or "").strip().replace("μ", "µ")
    checks["recognized_mass_concentration_unit"] = unit in ALLOWED_PM_UNITS

    checks["station_identity_present"] = bool(
        evidence.get("station_id") and evidence.get("location_id")
    )
    checks["source_record_identity_present"] = bool(evidence.get("source_record_id"))
    checks["event_time_timezone_aware"] = (
        _utc_datetime(evidence.get("valid_time_utc")) is not None
    )
    checks["raw_response_body_sha256_present"] = _is_sha256(
        evidence.get("raw_response_body_sha256")
    )
    checks["exact_http_response_binding"] = (
        evidence.get("http_response_binding_status") == "bound_to_exact_http_response"
    )
    event_time = _utc_datetime(evidence.get("valid_time_utc"))
    retrieval_time = _utc_datetime(evidence.get("response_received_at_utc"))
    checks["response_retrieval_timestamp_present"] = retrieval_time is not None
    checks["retrieval_not_before_event"] = (
        retrieval_time is not None
        and event_time is not None
        and retrieval_time >= event_time
    )

    def _catalogue_response_set_is_bound(key: str) -> bool:
        descriptors = evidence.get(key)
        if not isinstance(descriptors, list) or not descriptors:
            return False
        for descriptor in descriptors:
            if not isinstance(descriptor, dict):
                return False
            if descriptor.get("binding_status") != "bound_to_exact_http_response":
                return False
            if not _is_sha256(descriptor.get("response_body_sha256")):
                return False
            try:
                http_status = int(descriptor.get("http_status") or 0)
            except (TypeError, ValueError):
                return False
            if not 200 <= http_status < 300:
                return False
            if _utc_datetime(descriptor.get("response_received_at_utc")) is None:
                return False
        return True

    checks["sensor_catalogue_exact_response_lineage"] = (
        _catalogue_response_set_is_bound("sensor_catalogue_response_descriptors")
    )
    checks["location_catalogue_exact_response_lineage"] = (
        _catalogue_response_set_is_bound("location_catalogue_response_descriptors")
    )

    interval_seconds = evidence.get("averaging_period_seconds")
    try:
        interval_value = float(interval_seconds)
    except (TypeError, ValueError):
        interval_value = float("nan")
    checks["averaging_period_explicit_and_reviewed"] = (
        math.isfinite(interval_value)
        and interval_value > 0
        and _truth(evidence.get("averaging_period_reviewed"))
    )
    checks["quality_flags_reviewed_and_clear"] = _truth(
        evidence.get("quality_flags_reviewed")
    ) and _truth(evidence.get("quality_flags_clear"))
    checks["sensor_quality_independently_approved"] = _truth(
        evidence.get("sensor_quality_approved")
    ) and bool(evidence.get("sensor_quality_approval_reference"))

    calibration_hash = evidence.get("calibration_certificate_sha256")
    calibration_from = _utc_datetime(evidence.get("calibration_valid_from_utc"))
    calibration_to = _utc_datetime(evidence.get("calibration_valid_to_utc"))
    event_time = _utc_datetime(evidence.get("valid_time_utc"))
    calibration_covers_event = (
        _is_sha256(calibration_hash)
        and calibration_from is not None
        and calibration_to is not None
        and event_time is not None
        and calibration_from <= event_time <= calibration_to
    )
    checks["calibration_certificate_valid_for_event"] = (
        calibration_covers_event
        and _truth(evidence.get("calibration_independently_verified"))
    )

    checks["temporal_coverage_review_passed"] = _truth(
        evidence.get("temporal_coverage_reviewed")
    ) and _truth(evidence.get("temporal_coverage_passed"))
    checks["event_value_conflict_cleared"] = (
        int(evidence.get("distinct_value_unit_variants") or 0) == 1
        and int(evidence.get("historical_conflict_variants") or 0) <= 1
        and not _truth(evidence.get("event_conflict_quarantined"))
    )

    checks["original_axis_coordinate_verified"] = (
        evidence.get("coordinate_match_status") == "UNIQUE_POINT_IN_POLYGON_MATCH"
        and not _truth(evidence.get("coordinate_axis_swap_suspected"))
        and _truth(evidence.get("coordinate_order_independently_verified"))
    )
    checks["non_mobile_station"] = not _truth(evidence.get("is_mobile_station"))

    comparison_support = evidence.get("comparison_target_support")
    # This gate is intentionally station-point only. Governorate-wide
    # support needs a separate multi-station representativeness contract.
    checks["spatial_support_compatible"] = comparison_support == "station_point"

    checks["license_reuse_review_passed"] = (
        _truth(evidence.get("license_reuse_reviewed"))
        and _truth(evidence.get("license_reuse_approved"))
        and bool(evidence.get("license_review_reference"))
    )
    checks["data_owner_approval_present"] = _truth(
        evidence.get("data_owner_approved_for_research")
    ) and bool(evidence.get("data_owner_approval_reference"))
    checks["reviewer_signoff_present"] = (
        bool(evidence.get("reviewer_id"))
        and bool(evidence.get("reviewed_at_utc"))
        and _utc_datetime(evidence.get("reviewed_at_utc")) is not None
    )

    blockers = [name for name, passed in checks.items() if not passed]
    eligible = not blockers
    return {
        "decision": (
            "ELIGIBLE_FOR_APPROVED_STATION_POINT_RESEARCH_VALIDATION"
            if eligible
            else "BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE"
        ),
        "checks": checks,
        "blocking_requirements": blockers,
        "candidate_label_eligible": bool(eligible),
        "operational_pit_predictor_eligible": False,
        "governorate_area_label_eligible": False,
        "evidence_sha256": hashlib.sha256(
            json.dumps(
                evidence,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            ).encode("utf-8")
        ).hexdigest(),
        "approval_scope": (
            "research_station_point_validation_only" if eligible else "none"
        ),
        "note": (
            "A passing research-point gate is not regulatory certification and does not "
            "authorize production, ML Gold, operational PIT use, or national area-label substitution."
        ),
    }
