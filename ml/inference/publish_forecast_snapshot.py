"""Fail-closed publisher for the five-day Forecast Gold JSON snapshot.

The publisher performs no model inference and no data ingestion. It accepts an
already-generated candidate batch and a separately approved, exact-scope
production release record, then atomically publishes only complete forecast
dates that pass the canonical product and source-provenance gates.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from math import isfinite
from pathlib import Path
from typing import Any

from ml.inference.forecast_product import (
    assess_forecast_coverage,
    forecast_selection_dates,
)

FORBIDDEN_OPERATIONAL_TARGETS = {"modeled_reanalysis_emulation"}
BATCH_METADATA_FIELDS = (
    "forecast_batch_id",
    "forecast_origin_utc",
    "generated_at_utc",
    "model_version",
    "data_snapshot_id",
    "target_semantics",
)


def _string_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, Sequence):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _require_non_empty(mapping: Mapping[str, Any], field: str) -> str:
    value = str(mapping.get(field, "")).strip()
    if not value:
        raise ValueError(f"Missing required field: {field}.")
    return value


def _validate_release_approval(
    approval: Mapping[str, Any],
    candidate: Mapping[str, Any],
) -> tuple[str, str, dict[str, str]]:
    if str(approval.get("status", "")).upper() != "APPROVED":
        raise ValueError("A separate approved production release record is required.")
    approval_id = _require_non_empty(approval, "approval_id")
    approval_hash = _require_non_empty(approval, "approval_sha256")
    if not re.fullmatch(r"[a-fA-F0-9]{64}", approval_hash):
        raise ValueError(
            "Production approval must include its 64-character SHA-256 digest."
        )
    scope = approval.get("approved_scope")
    if not isinstance(scope, Mapping):
        raise ValueError(
            "Production release approval must bind an approved_scope object."
        )
    for field in BATCH_METADATA_FIELDS:
        candidate_value = _require_non_empty(candidate, field)
        approved_value = str(scope.get(field, "")).strip()
        if approved_value != candidate_value:
            raise ValueError(
                f"Production approval scope does not match candidate metadata: {field}."
            )
    normalized_scope = {
        field: str(scope[field]).strip() for field in BATCH_METADATA_FIELDS
    }
    return approval_id, approval_hash.lower(), normalized_scope


def build_publishable_snapshot(
    candidate: Mapping[str, Any],
    production_approval: Mapping[str, Any],
    *,
    local_now: date | datetime | str,
) -> dict[str, Any]:
    """Validate a forecast candidate and build a production-publishable snapshot.

    Incomplete dates are permitted at the batch level, but only dates with all
    27 governors × 3 periods × 2 pollutants are exposed through available_dates.
    At least one complete date is required to publish anything.
    """
    if not isinstance(candidate, Mapping):
        raise TypeError("candidate must be a mapping.")
    if not isinstance(production_approval, Mapping):
        raise TypeError("production_approval must be a mapping.")

    target_semantics = _require_non_empty(candidate, "target_semantics")
    if target_semantics in FORBIDDEN_OPERATIONAL_TARGETS:
        raise ValueError(
            "CAMS EAC4 reanalysis emulation cannot be published as an operational forecast."
        )
    approval_id, approval_hash, approval_scope = _validate_release_approval(
        production_approval, candidate
    )

    governorate_codes = candidate.get("governorate_codes")
    if not isinstance(governorate_codes, list) or len(governorate_codes) != 27:
        raise ValueError("Exactly 27 governorate codes are required.")
    normalized_codes = [str(code).strip().zfill(2) for code in governorate_codes]
    if (
        any(
            not re.fullmatch(r"[0-9]{2}", code) or code == "00"
            for code in normalized_codes
        )
        or len(set(normalized_codes)) != 27
    ):
        raise ValueError("Governorate codes must contain 27 unique valid codes.")

    try:
        max_source_age = float(candidate.get("max_source_age_minutes"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Candidate must declare max_source_age_minutes.") from exc
    if not isfinite(max_source_age) or max_source_age <= 0:
        raise ValueError("max_source_age_minutes must be finite and positive.")

    raw_records = candidate.get("records")
    if not isinstance(raw_records, list) or not raw_records:
        raise ValueError("Candidate must contain a non-empty records list.")

    normalized_records: list[dict[str, Any]] = []
    calibrated = candidate.get("prediction_intervals_calibrated") is True
    if calibrated:
        _require_non_empty(candidate, "calibration_report_id")

    for index, raw in enumerate(raw_records):
        if not isinstance(raw, Mapping):
            raise ValueError(f"Forecast record {index} must be an object.")
        row = dict(raw)
        for field in BATCH_METADATA_FIELDS:
            if str(row.get(field, "")).strip() != _require_non_empty(candidate, field):
                raise ValueError(
                    f"Forecast record {index} has a batch metadata mismatch: {field}."
                )
        if str(row.get("unit", "")).strip().lower() != "ug/m3":
            raise ValueError(f"Forecast record {index} must use ug/m3.")

        if row.get("native_period_coverage_verified") is not True:
            row["quality_status"] = "NATIVE_PERIOD_COVERAGE_UNVERIFIED"

        cohorts = _string_list(row.get("source_cohorts"))
        model_runs = _string_list(row.get("source_model_run_ids"))
        response_hashes = _string_list(row.get("source_response_hashes"))
        if not cohorts or not (model_runs or response_hashes):
            row["quality_status"] = "SOURCE_LINEAGE_INCOMPLETE"
        if response_hashes and any(
            not re.fullmatch(r"[a-fA-F0-9]{64}", digest) for digest in response_hashes
        ):
            row["quality_status"] = "INVALID_SOURCE_RESPONSE_HASH"

        try:
            freshness = float(row.get("source_freshness_minutes"))
        except (TypeError, ValueError):
            freshness = float("nan")
        if not isfinite(freshness) or freshness < 0 or freshness > max_source_age:
            row["quality_status"] = "STALE_OR_UNVERIFIED_SOURCE"

        if calibrated:
            try:
                lower = float(row.get("lower_bound"))
                prediction = float(row.get("prediction"))
                upper = float(row.get("upper_bound"))
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Forecast record {index} lacks calibrated interval bounds."
                ) from exc
            if not (
                isfinite(lower)
                and isfinite(prediction)
                and isfinite(upper)
                and 0 <= lower <= prediction <= upper
            ):
                raise ValueError(
                    f"Forecast record {index} has invalid calibrated bounds."
                )
        else:
            row["lower_bound"] = None
            row["upper_bound"] = None

        normalized_records.append(row)

    forecast_dates = forecast_selection_dates(local_now)
    coverage = assess_forecast_coverage(
        normalized_records,
        normalized_codes,
        forecast_dates,
    )
    if coverage.unexpected_row_count:
        raise ValueError(
            "Candidate contains rows outside the active rolling five-day window."
        )
    if coverage.duplicate_key_count:
        raise ValueError("Duplicate forecast business keys block publication.")
    if coverage.metadata_conflicts:
        raise ValueError("Mixed batch metadata blocks publication.")
    if not coverage.complete_dates:
        raise ValueError(
            "No complete forecast date is available; at least one date must pass all 162 slots."
        )

    complete_date_set = set(coverage.complete_dates)
    published_records = [
        row
        for row in normalized_records
        if str(row.get("forecast_date", "")) in complete_date_set
        and str(row.get("quality_status", "")).upper() in {"PASS", "PASSED"}
    ]
    quarantined_records = [
        row
        for row in normalized_records
        if str(row.get("forecast_date", "")) not in complete_date_set
    ]
    snapshot: dict[str, Any] = dict(candidate)
    snapshot.update(
        {
            "schema_version": "1.0",
            "validation_status": "passed",
            "publication_status": "PUBLISHED",
            "production_release_status": "APPROVED",
            "production_release_approval_id": approval_id,
            "production_release_approval_sha256": approval_hash,
            "production_release_approval_scope": approval_scope,
            "governorate_codes": normalized_codes,
            "records": published_records,
            "quarantined_records": quarantined_records,
            "raw_candidate_row_count": len(normalized_records),
            "prediction_intervals_calibrated": calibrated,
            "available_dates": list(coverage.complete_dates),
            "incomplete_dates": list(coverage.incomplete_dates),
            "coverage_report": coverage.to_dict(),
        }
    )
    return snapshot


def _atomic_json_write(
    path: Path, payload: Mapping[str, Any], *, overwrite: bool
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        existing = json.loads(path.read_text(encoding="utf-8"))
        if existing != payload:
            raise FileExistsError(
                f"Forecast batch archive already exists with different content: {path}"
            )
        return

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists() and not overwrite:
            existing = json.loads(path.read_text(encoding="utf-8"))
            if existing != payload:
                raise FileExistsError(
                    f"Forecast batch archive already exists with different content: {path}"
                )
            return
        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def publish_forecast_snapshot(
    candidate: Mapping[str, Any],
    production_approval: Mapping[str, Any],
    destination: str | Path,
    *,
    local_now: date | datetime | str,
) -> dict[str, Any]:
    """Archive an immutable batch and atomically update the latest snapshot."""
    snapshot = build_publishable_snapshot(
        candidate,
        production_approval,
        local_now=local_now,
    )
    path = Path(destination)
    batch_id = _require_non_empty(snapshot, "forecast_batch_id")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", batch_id):
        raise ValueError(
            "forecast_batch_id contains characters unsafe for archive naming."
        )

    archive_path = path.parent / "forecast_batches" / f"{batch_id}.json"
    _atomic_json_write(archive_path, snapshot, overwrite=False)
    _atomic_json_write(path, snapshot, overwrite=True)
    return snapshot
