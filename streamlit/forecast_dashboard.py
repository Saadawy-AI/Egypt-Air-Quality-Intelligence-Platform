"""Read and gate the published five-day forecast snapshot for Streamlit.

The dashboard never creates predictions. It displays only a separately published,
validated snapshot whose rows pass the canonical ML forecast-product contract.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from math import isfinite
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ml.inference.forecast_product import (
    ForecastCoverageReport,
    assess_forecast_coverage,
    forecast_selection_dates,
)

CAIRO = ZoneInfo("Africa/Cairo")


def _string_items(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    try:
        return [str(item).strip() for item in value if str(item).strip()]
    except TypeError:
        return []


@dataclass(frozen=True)
class PublishedForecast:
    """Validated view of one published forecast snapshot."""

    snapshot: dict[str, Any]
    report: ForecastCoverageReport
    records: tuple[dict[str, Any], ...]
    available_dates: tuple[str, ...]


def load_published_forecast_snapshot(
    path: str | Path,
    *,
    local_now: date | datetime | str | None = None,
) -> PublishedForecast:
    """Load a separately published snapshot and expose only complete dates.

    Required top-level fields:
      validation_status='passed', publication_status='PUBLISHED',
      governorate_codes=[27 unique codes], records=[forecast rows].
    """
    snapshot_path = Path(path)
    if not snapshot_path.is_file():
        raise FileNotFoundError(
            f"Published forecast snapshot is unavailable: {snapshot_path}"
        )

    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    if not isinstance(snapshot, dict):
        raise ValueError("Forecast snapshot must be a JSON object.")
    if snapshot.get("validation_status") != "passed":
        raise ValueError("Forecast snapshot has not passed its publication validation.")
    if snapshot.get("publication_status") != "PUBLISHED":
        raise ValueError("Forecast snapshot is not separately approved and published.")
    if snapshot.get("production_release_status") != "APPROVED" or not snapshot.get(
        "production_release_approval_id"
    ):
        raise ValueError("A separate production release approval is required.")
    approval_hash = str(snapshot.get("production_release_approval_sha256", ""))
    if not re.fullmatch(r"[a-fA-F0-9]{64}", approval_hash):
        raise ValueError(
            "Published snapshot must bind the SHA-256 of its release approval."
        )
    approval_scope = snapshot.get("production_release_approval_scope")
    if not isinstance(approval_scope, dict):
        raise ValueError(
            "Published snapshot is missing its exact production approval scope."
        )
    for field in (
        "forecast_batch_id",
        "forecast_origin_utc",
        "generated_at_utc",
        "model_version",
        "data_snapshot_id",
        "target_semantics",
    ):
        if (
            str(approval_scope.get(field, "")).strip()
            != str(snapshot.get(field, "")).strip()
        ):
            raise ValueError(f"Production approval scope mismatch: {field}.")
    if snapshot.get("target_semantics") == "modeled_reanalysis_emulation":
        raise ValueError(
            "CAMS EAC4 reanalysis emulation cannot be presented as an operational forecast."
        )

    governorate_codes = snapshot.get("governorate_codes")
    if not isinstance(governorate_codes, list) or len(governorate_codes) != 27:
        raise ValueError("Published snapshot must declare all 27 governorate codes.")
    normalized_codes = [str(code).strip().zfill(2) for code in governorate_codes]
    if len(set(normalized_codes)) != 27:
        raise ValueError("Published snapshot contains duplicate governorate codes.")

    records = snapshot.get("records")
    if not isinstance(records, list):
        raise ValueError("Published snapshot records must be a list.")
    if not records:
        raise ValueError("Published forecast snapshot contains no prediction records.")
    if any(not isinstance(row, dict) for row in records):
        raise ValueError("Every published forecast record must be a JSON object.")
    metadata_fields = (
        "forecast_batch_id",
        "forecast_origin_utc",
        "generated_at_utc",
        "model_version",
        "data_snapshot_id",
        "target_semantics",
    )
    for field in metadata_fields:
        expected = str(snapshot.get(field, "")).strip()
        if not expected:
            raise ValueError(f"Published snapshot is missing top-level {field}.")
        if any(str(row.get(field, "")).strip() != expected for row in records):
            raise ValueError(
                f"Forecast rows do not match top-level snapshot metadata: {field}."
            )
    if any(str(row.get("unit", "")).strip().lower() != "ug/m3" for row in records):
        raise ValueError("Published forecast rows must use the canonical ug/m3 unit.")
    try:
        max_source_age = float(snapshot.get("max_source_age_minutes"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Snapshot must declare max_source_age_minutes.") from exc
    if not isfinite(max_source_age) or max_source_age <= 0:
        raise ValueError("max_source_age_minutes must be a finite positive number.")
    if local_now is None:
        local_now = datetime.now(CAIRO)
    snapshot_age_minutes = 0.0
    if isinstance(local_now, datetime):
        if local_now.tzinfo is None or local_now.utcoffset() is None:
            raise ValueError("local_now datetime must be timezone-aware.")
        try:
            generated_at = datetime.fromisoformat(
                str(snapshot["generated_at_utc"]).replace("Z", "+00:00")
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Snapshot generated_at_utc must be a valid timestamp."
            ) from exc
        if generated_at.tzinfo is None or generated_at.utcoffset() is None:
            raise ValueError("Snapshot generated_at_utc must be timezone-aware.")
        snapshot_age_minutes = (
            local_now.astimezone(ZoneInfo("UTC"))
            - generated_at.astimezone(ZoneInfo("UTC"))
        ).total_seconds() / 60.0
        if snapshot_age_minutes < -5:
            raise ValueError(
                "Published forecast snapshot has a future generated_at_utc."
            )
        snapshot_age_minutes = max(snapshot_age_minutes, 0.0)

    validated_records = []
    for raw_row in records:
        row = dict(raw_row)
        try:
            age = float(row.get("source_freshness_minutes"))
        except (TypeError, ValueError):
            age = float("nan")
        if not isfinite(age) or age < 0 or age + snapshot_age_minutes > max_source_age:
            row["quality_status"] = "STALE_OR_UNVERIFIED_SOURCE"
        cohorts = _string_items(row.get("source_cohorts"))
        model_runs = _string_items(row.get("source_model_run_ids"))
        response_hashes = _string_items(row.get("source_response_hashes"))
        if not cohorts or not (model_runs or response_hashes):
            row["quality_status"] = "SOURCE_LINEAGE_INCOMPLETE"
        if any(
            not re.fullmatch(r"[a-fA-F0-9]{64}", digest) for digest in response_hashes
        ):
            row["quality_status"] = "INVALID_SOURCE_RESPONSE_HASH"
        if row.get("native_period_coverage_verified") is not True:
            row["quality_status"] = "NATIVE_PERIOD_COVERAGE_UNVERIFIED"
        validated_records.append(row)
    records = validated_records

    forecast_dates = forecast_selection_dates(local_now)
    report = assess_forecast_coverage(records, normalized_codes, forecast_dates)

    if report.unexpected_row_count:
        raise ValueError(
            "Forecast batch contains rows outside the current rolling five-day window."
        )
    if report.metadata_conflicts:
        raise ValueError(
            "Forecast batch contains mixed batch/model/snapshot/target metadata: "
            f"{sorted(report.metadata_conflicts)}"
        )

    # Incomplete dates are retained in the audit report, but cannot be selected.
    complete_date_set = set(report.complete_dates)
    current_records = tuple(
        row for row in records if str(row.get("forecast_date")) in complete_date_set
    )
    return PublishedForecast(
        snapshot=snapshot,
        report=report,
        records=current_records,
        available_dates=report.complete_dates,
    )


def filter_forecast_records(
    records: tuple[dict[str, Any], ...] | list[dict[str, Any]],
    *,
    governorate_code: str,
    forecast_date: str,
    period_code: str | None = None,
) -> list[dict[str, Any]]:
    """Select rows without altering pollutant values or source semantics."""
    code = str(governorate_code).strip().zfill(2)
    selected = [
        row
        for row in records
        if str(row.get("governorate_code", "")).strip().zfill(2) == code
        and str(row.get("forecast_date", "")) == forecast_date
        and (
            period_code is None
            or str(row.get("period_code", "")).strip().upper() == period_code.upper()
        )
    ]
    return selected
