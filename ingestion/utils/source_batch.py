"""Deterministic response-snapshot metadata (not extraction occurrence identity).

The legacy source_batch_id field is retained for compatibility, but it is a
content-derived snapshot identifier. Never pass it to the cross-batch registry
as batch_ref. Use the versioned source_envelope contract with a durable,
retry-stable source_batch_ref for occurrence-level lineage.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Mapping

from ingestion.sources import SOURCE_REGISTRY


_PROVIDER_NAMES = {
    "openaq": "OpenAQ",
    "open_meteo_air_quality": "Open-Meteo",
    "open_meteo_weather": "Open-Meteo",
}


def canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def build_source_batch_metadata(
    *,
    source_code: str,
    dataset: str,
    retrieval_mode: str,
    endpoint: str,
    request_parameters: Mapping[str, Any],
    requested_time_range: Mapping[str, Any] | None,
    response_payload: Any,
    retrieved_at_utc: datetime | None = None,
) -> dict[str, Any]:
    """Build deterministic response snapshot metadata.

    This function intentionally does not mint a source_batch_ref: it cannot
    guarantee retry-stable extraction occurrence identity across process
    restarts. The returned source_batch_snapshot_id hashes request scope and
    canonical response content. source_batch_id is a legacy alias only.
    """
    if not all(
        isinstance(value, str) and value.strip()
        for value in (
            source_code,
            dataset,
            retrieval_mode,
            endpoint,
        )
    ):
        raise ValueError("source batch identity fields must be non-empty strings")
    if source_code not in SOURCE_REGISTRY:
        raise ValueError(f"unsupported source_code: {source_code}")
    source = SOURCE_REGISTRY[source_code]
    if source["status"] != "active":
        raise ValueError(f"source is not active: {source_code}")
    if dataset != source["dataset"]:
        raise ValueError(
            f"dataset mismatch for {source_code}: expected {source['dataset']}, got {dataset}"
        )
    if not isinstance(request_parameters, Mapping):
        raise ValueError("request_parameters must be a mapping")
    if requested_time_range is not None and not isinstance(
        requested_time_range, Mapping
    ):
        raise ValueError("requested_time_range must be a mapping or None")
    if retrieval_mode not in {"latest", "historical", "realtime", "backfill"}:
        raise ValueError(f"unsupported retrieval_mode: {retrieval_mode}")

    retrieved = retrieved_at_utc or datetime.now(timezone.utc)
    if retrieved.tzinfo is None or retrieved.utcoffset() is None:
        raise ValueError("retrieved_at_utc must be timezone-aware")
    retrieved = retrieved.astimezone(timezone.utc)
    response_json = canonical_json(response_payload)
    response_digest = hashlib.sha256(response_json.encode("utf-8")).hexdigest()
    identity_payload = {
        "source_code": source_code,
        "dataset": dataset,
        "retrieval_mode": retrieval_mode,
        "endpoint": endpoint,
        "request_parameters": dict(request_parameters),
        "requested_time_range": requested_time_range,
        "response_sha256": response_digest,
    }
    identity = hashlib.sha256(
        canonical_json(identity_payload).encode("utf-8")
    ).hexdigest()
    snapshot_id = f"sb1-{identity[:24]}"
    return {
        "source_name": source_code,
        "provider": _PROVIDER_NAMES[source_code],
        "dataset": dataset,
        "source_type": source["source_type"],
        "api_endpoint": endpoint,
        "request_parameters": dict(request_parameters),
        "retrieval_timestamp_utc": retrieved.isoformat().replace("+00:00", "Z"),
        "requested_time_range": requested_time_range,
        "retrieval_mode": retrieval_mode,
        "source_batch_snapshot_id": snapshot_id,
        "source_batch_semantics": "response_content_snapshot",
        "source_batch_id": snapshot_id,  # deprecated compatibility alias
        "response_content_sha256": response_digest,
        "schema_version": "1.0",
        "ingestion_software_version": "local-repository-1",
    }
