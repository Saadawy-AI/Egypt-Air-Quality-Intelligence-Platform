"""Fail-closed intake contract for an official Egyptian ambient-air station data release.

This validates the delivered package's structure, station references, timestamps,
units, event identities and release metadata. It does not certify measurements,
promote training labels, or authorize model training/production.
"""

from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any, Mapping, Sequence

ALLOWED_POLLUTANTS = {"PM25", "PM10"}
ALLOWED_UNITS = {"ug/m3", "µg/m³", "μg/m³", "mcg/m3"}
ALLOWED_QUALITY_STATUSES = {"valid", "suspect", "invalid", "missing", "not_provided"}
ALLOWED_TIMESTAMP_SEMANTICS = {
    "interval_start",
    "interval_end",
    "interval_midpoint",
    "provider_valid_time",
}


def _utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 timestamp string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone offset")
    return parsed.astimezone(timezone.utc)


def _sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _positive_seconds(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and float(value) > 0
    )


def _finite_nonnegative(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and float(value) >= 0
    )


def validate_station_inventory(
    stations: Sequence[Mapping[str, Any]],
    *,
    inventory_as_of_date: str,
) -> dict[str, Any]:
    """Validate station metadata without assuming the advertised national count."""
    errors: list[str] = []
    warnings: list[str] = []
    try:
        as_of = date.fromisoformat(inventory_as_of_date)
    except (TypeError, ValueError):
        as_of = None
        errors.append("inventory_as_of_date must be YYYY-MM-DD")

    seen: set[str] = set()
    normalized: dict[str, Mapping[str, Any]] = {}
    for index, station in enumerate(stations):
        prefix = f"stations[{index}]"
        if not isinstance(station, Mapping):
            errors.append(f"{prefix} must be an object")
            continue
        station_id = str(station.get("station_id") or "").strip()
        if not station_id:
            errors.append(f"{prefix}.station_id is required")
            continue
        if station_id in seen:
            errors.append(f"duplicate station_id: {station_id}")
            continue
        seen.add(station_id)
        normalized[station_id] = station

        latitude, longitude = station.get("latitude"), station.get("longitude")
        if not _finite_number(latitude) or not -90 <= float(latitude) <= 90:
            errors.append(f"{prefix}.latitude must be valid WGS84 latitude")
        if not _finite_number(longitude) or not -180 <= float(longitude) <= 180:
            errors.append(f"{prefix}.longitude must be valid WGS84 longitude")
        for field in (
            "governorate_code",
            "station_class",
            "status",
            "measurement_method",
        ):
            if not str(station.get(field) or "").strip():
                errors.append(f"{prefix}.{field} is required")
        pollutants = station.get("supported_pollutants")
        if not isinstance(pollutants, list) or not pollutants:
            errors.append(f"{prefix}.supported_pollutants must be a non-empty list")
        elif any(item not in ALLOWED_POLLUTANTS for item in pollutants):
            errors.append(
                f"{prefix}.supported_pollutants contains unsupported pollutant codes"
            )
        try:
            active_from = _utc(
                station.get("active_from_utc"), f"{prefix}.active_from_utc"
            )
        except ValueError as exc:
            active_from = None
            errors.append(str(exc))
        active_to_value = station.get("active_to_utc")
        if active_to_value in (None, ""):
            active_to = None
        else:
            try:
                active_to = _utc(active_to_value, f"{prefix}.active_to_utc")
            except ValueError as exc:
                active_to = None
                errors.append(str(exc))
        if active_from and active_to and active_to <= active_from:
            errors.append(f"{prefix}.active_to_utc must be later than active_from_utc")
        if as_of and active_from and active_from.date() > as_of:
            warnings.append(
                f"{station_id}: deployment begins after inventory as-of date"
            )

    if not stations:
        errors.append("station inventory must not be empty")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "station_count": len(normalized),
        "station_ids": sorted(normalized),
        "stations_by_id": normalized,
    }


def _finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def validate_reference_station_dataset(
    manifest: Mapping[str, Any],
    stations: Sequence[Mapping[str, Any]],
    measurements: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Validate a delivered official station package; never authorizes model training."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(manifest, Mapping):
        raise TypeError("manifest must be a mapping")

    for field in (
        "dataset_id",
        "source_authority",
        "source_program",
        "release_version",
        "source_release_reference",
        "inventory_as_of_date",
        "timezone",
    ):
        if not str(manifest.get(field) or "").strip():
            errors.append(f"manifest.{field} is required")

    if manifest.get("timestamp_semantics") not in ALLOWED_TIMESTAMP_SEMANTICS:
        errors.append(
            "manifest.timestamp_semantics must explicitly describe measurement timestamp semantics"
        )
    try:
        period_start = _utc(
            manifest.get("data_period_start_utc"), "data_period_start_utc"
        )
        period_end = _utc(manifest.get("data_period_end_utc"), "data_period_end_utc")
        if period_end <= period_start:
            errors.append(
                "data_period_end_utc must be later than data_period_start_utc"
            )
    except ValueError as exc:
        period_start = period_end = None
        errors.append(str(exc))

    try:
        _utc(manifest.get("manifest_created_at_utc"), "manifest_created_at_utc")
    except ValueError as exc:
        errors.append(str(exc))

    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        errors.append("manifest.files must be a non-empty list")
    else:
        for index, item in enumerate(files):
            if not isinstance(item, Mapping):
                errors.append(f"manifest.files[{index}] must be an object")
                continue
            if not str(item.get("path") or "").strip():
                errors.append(f"manifest.files[{index}].path is required")
            if not _sha256(item.get("sha256")):
                errors.append(
                    f"manifest.files[{index}].sha256 must be lowercase SHA-256"
                )
            if (
                not isinstance(item.get("row_count"), int)
                or isinstance(item.get("row_count"), bool)
                or item["row_count"] < 0
            ):
                errors.append(
                    f"manifest.files[{index}].row_count must be a non-negative integer"
                )

    inventory = validate_station_inventory(
        stations,
        inventory_as_of_date=str(manifest.get("inventory_as_of_date") or ""),
    )
    errors.extend(inventory["errors"])
    warnings.extend(inventory["warnings"])
    stations_by_id = inventory["stations_by_id"]

    row_ids: set[str] = set()
    event_groups: dict[tuple[Any, ...], list[Mapping[str, Any]]] = defaultdict(list)
    valid_rows = 0
    quality_counts: dict[str, int] = defaultdict(int)
    for index, row in enumerate(measurements):
        prefix = f"measurements[{index}]"
        if not isinstance(row, Mapping):
            errors.append(f"{prefix} must be an object")
            continue

        record_id = str(row.get("source_record_id") or "").strip()
        if not record_id:
            errors.append(f"{prefix}.source_record_id is required")
        elif record_id in row_ids:
            errors.append(f"duplicate source_record_id: {record_id}")
        row_ids.add(record_id)

        station_id = str(row.get("station_id") or "").strip()
        station = stations_by_id.get(station_id)
        if not station:
            errors.append(
                f"{prefix} references unknown station_id: {station_id or '<empty>'}"
            )

        pollutant = str(row.get("pollutant_code") or "").upper()
        if pollutant not in ALLOWED_POLLUTANTS:
            errors.append(f"{prefix}.pollutant_code must be PM25 or PM10")
        elif station and pollutant not in (station.get("supported_pollutants") or []):
            errors.append(f"{prefix} pollutant is not listed for station {station_id}")

        try:
            observed_at = _utc(row.get("observed_at_utc"), f"{prefix}.observed_at_utc")
        except ValueError as exc:
            observed_at = None
            errors.append(str(exc))
        if (
            observed_at
            and period_start
            and period_end
            and not period_start <= observed_at <= period_end
        ):
            errors.append(
                f"{prefix}.observed_at_utc is outside the declared dataset period"
            )

        if observed_at and station:
            try:
                active_from = _utc(
                    station.get("active_from_utc"),
                    f"station {station_id} active_from_utc",
                )
                active_to_raw = station.get("active_to_utc")
                active_to = (
                    _utc(active_to_raw, f"station {station_id} active_to_utc")
                    if active_to_raw
                    else None
                )
                if observed_at < active_from or (
                    active_to and observed_at >= active_to
                ):
                    errors.append(f"{prefix} falls outside station deployment interval")
            except ValueError as exc:
                errors.append(str(exc))

        if not _positive_seconds(row.get("averaging_period_seconds")):
            errors.append(f"{prefix}.averaging_period_seconds must be positive")
        value = row.get("concentration_value")
        if not _finite_nonnegative(value):
            errors.append(
                f"{prefix}.concentration_value must be finite and non-negative"
            )
        unit = str(row.get("unit") or "").strip()
        if unit not in ALLOWED_UNITS:
            errors.append(
                f"{prefix}.unit must be an explicit supported µg/m³ unit; no implicit conversion"
            )
        quality = str(row.get("quality_status") or "not_provided").lower()
        if quality not in ALLOWED_QUALITY_STATUSES:
            errors.append(f"{prefix}.quality_status is not recognized")
        quality_counts[quality] += 1

        if (
            record_id
            and station_id
            and pollutant
            and observed_at
            and _positive_seconds(row.get("averaging_period_seconds"))
        ):
            event_key = (
                station_id,
                pollutant,
                int(row["averaging_period_seconds"]),
                observed_at.isoformat(),
            )
            event_groups[event_key].append(row)
        valid_rows += 1

    duplicate_groups = {
        key: group for key, group in event_groups.items() if len(group) > 1
    }
    conflicting_groups = {
        key: group
        for key, group in duplicate_groups.items()
        if len({(item.get("concentration_value"), item.get("unit")) for item in group})
        > 1
    }
    if duplicate_groups:
        errors.append(
            f"{len(duplicate_groups)} duplicate station-pollutant-averaging-time event groups require explicit revision reconciliation"
        )

    permission = str(manifest.get("reuse_permission_status") or "pending").lower()
    permission_approved = permission == "approved" and bool(
        manifest.get("reuse_approval_reference")
    )
    if permission != "approved":
        warnings.append("research reuse permission is not approved")
    elif not manifest.get("reuse_approval_reference"):
        warnings.append("reuse approval reference is missing")

    for field in (
        "qa_package_reference",
        "calibration_package_reference",
        "data_dictionary_reference",
    ):
        if not manifest.get(field):
            warnings.append(f"{field} is not supplied")

    advertised_counts = manifest.get("published_station_count_claims") or []
    if advertised_counts:
        warnings.append(
            "published station-count claims are retained as source assertions only; "
            "they are not used to infer inventory completeness"
        )

    integrity_pass = not errors and inventory["valid"]
    data_package_ready = (
        integrity_pass
        and permission_approved
        and bool(manifest.get("qa_package_reference"))
        and bool(manifest.get("calibration_package_reference"))
        and bool(manifest.get("data_dictionary_reference"))
    )

    return {
        "decision": "INTAKE_INTEGRITY_PASS" if integrity_pass else "INTAKE_BLOCKED",
        "intake_integrity_pass": integrity_pass,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "station_inventory_count": inventory["station_count"],
            "measurement_rows": valid_rows,
            "unique_source_record_ids": len(row_ids),
            "duplicate_event_groups": len(duplicate_groups),
            "conflicting_event_groups": len(conflicting_groups),
            "quality_status_counts": dict(sorted(quality_counts.items())),
        },
        "research_package_ready_for_independent_review": bool(data_package_ready),
        "reuse_permission_approved": bool(permission_approved),
        "eligible_for_training": False,
        "eligible_for_operational_use": False,
        "eligible_for_governorate_area_labels": False,
        "approval_scope": "intake_integrity_only",
        "note": (
            "An intake pass confirms structural consistency only. Station QA, calibration, "
            "representativeness, label eligibility, research approval and model-cohort "
            "authorization remain separate gates."
        ),
        "manifest_sha256": hashlib.sha256(
            repr(sorted((str(k), repr(v)) for k, v in manifest.items())).encode("utf-8")
        ).hexdigest(),
    }
