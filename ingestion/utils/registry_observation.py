"""Build strictly qualified observations for the cross-batch identity registry.

This opt-in adapter is not wired into production. Only versioned OpenAQ c2
fingerprints are eligible; Open-Meteo p2 remains provisional and is rejected
until its provider-vintage contract is approved.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Mapping

from ingestion.utils.source_envelope import validate_source_envelope

_SHA256 = re.compile(r"^c2-([0-9a-f]{64})$")
_SOURCE_BATCH_REF = re.compile(r"^sbr1-[0-9a-f]{32}$")


def _aware_utc(value, field: str) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


def build_registry_observation(
    record: Mapping, *, observed_at_utc: datetime | str
) -> dict:
    """Translate a typed Silver row to the PostgreSQL registry contract.

    source_batch_ref must be the persisted extraction occurrence reference
    from the source envelope, never a Spark micro-batch or Airflow run ID.
    """
    if not isinstance(record, Mapping):
        raise ValueError("record must be a mapping")
    source = record.get("source")
    dataset = record.get("source_dataset")
    if source != "openaq" or dataset != "openaq_measurements":
        raise ValueError("only contract-qualified OpenAQ rows are registry-eligible")
    record_id = record.get("record_id")
    if not isinstance(record_id, str) or not record_id.strip():
        raise ValueError("record_id must be non-empty")
    match = _SHA256.fullmatch(record.get("content_fingerprint") or "")
    if not match:
        raise ValueError("only versioned OpenAQ c2 SHA-256 fingerprints are eligible")
    batch_ref = record.get("source_batch_ref")
    if not isinstance(batch_ref, str) or not _SOURCE_BATCH_REF.fullmatch(batch_ref):
        raise ValueError("persisted source_batch_ref is missing or invalid")

    raw_envelope = record.get("source_envelope_json")
    if not isinstance(raw_envelope, str) or not raw_envelope.strip():
        raise ValueError("validated source_envelope_json is required")
    try:
        envelope = validate_source_envelope(json.loads(raw_envelope))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("source_envelope_json is invalid") from exc
    expected_envelope_fields = {
        "source_code": source,
        "dataset": dataset,
        "source_batch_ref": batch_ref,
    }
    for field, expected in expected_envelope_fields.items():
        if envelope[field] != expected:
            raise ValueError(
                f"typed Silver field does not match source envelope: {field}"
            )
    extraction_run_ref = record.get("extraction_run_ref")
    if extraction_run_ref != envelope["extraction_run_ref"]:
        raise ValueError(
            "typed Silver field does not match source envelope: extraction_run_ref"
        )

    event_time = _aware_utc(record.get("event_time"), "event_time")
    observed_at = _aware_utc(observed_at_utc, "observed_at_utc")
    return {
        "dataset": dataset,
        "record_id": record_id.strip(),
        "content_fingerprint": match.group(1),
        "batch_ref": batch_ref,
        "source_code": source,
        "event_time_utc": event_time,
        "observed_at_utc": observed_at,
    }
