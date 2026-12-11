"""Versioned source-envelope contract primitives.

Contract-only: callers must supply a durable source_batch_ref created and
persisted at the extraction boundary. This module deliberately does not
generate occurrence IDs because retries must reuse the original reference.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Mapping

from ingestion.sources import SOURCE_REGISTRY

ENVELOPE_VERSION = "1.0"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:+/-]{0,199}$")


def _required_ref(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _REF.fullmatch(value.strip()):
        raise ValueError(
            f"{field} must be a stable non-empty reference (max 200 chars)"
        )
    return value.strip()


def _utc(value: str | datetime, field: str) -> str:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    else:
        raise ValueError(f"{field} must be an ISO-8601 timestamp")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit UTC offset")
    return (
        parsed.astimezone(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def response_sha256(payload: Any) -> str:
    """Hash canonical JSON response content, not retrieval occurrence identity."""
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def derive_source_batch_ref(
    *,
    extraction_run_ref: str,
    source_code: str,
    dataset: str,
    endpoint: str,
    retrieval_mode: str,
    request_parameters: Mapping[str, Any],
    requested_time_range: Mapping[str, Any] | None = None,
) -> str:
    """Derive a retry-stable occurrence ref from a durable orchestration run.

    The reference deliberately excludes response content and retrieval time:
    a retry of the same endpoint request within one Airflow run reuses the
    reference even if the provider response changes. A new run gets a new ref.
    """
    run_ref = _required_ref(extraction_run_ref, "extraction_run_ref")
    if not all(
        isinstance(value, str) and value.strip()
        for value in (
            source_code,
            dataset,
            endpoint,
        )
    ):
        raise ValueError("source batch scope fields must be non-empty strings")
    if retrieval_mode not in {
        "latest",
        "historical",
        "realtime",
        "backfill",
        "forecast",
    }:
        raise ValueError("unsupported retrieval_mode")
    if not isinstance(request_parameters, Mapping):
        raise ValueError("request_parameters must be a mapping")
    if requested_time_range is not None and not isinstance(
        requested_time_range, Mapping
    ):
        raise ValueError("requested_time_range must be a mapping or None")
    scope = {
        "extraction_run_ref": run_ref,
        "source_code": source_code,
        "dataset": dataset,
        "endpoint": endpoint.strip(),
        "retrieval_mode": retrieval_mode,
        "request_parameters": dict(request_parameters),
        "requested_time_range": None
        if requested_time_range is None
        else dict(requested_time_range),
    }
    digest = hashlib.sha256(
        json.dumps(
            scope,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    return f"sbr1-{digest[:32]}"


def build_source_envelope(
    *,
    source_code: str,
    dataset: str,
    source_batch_ref: str,
    extraction_run_ref: str,
    retrieved_at_utc: str | datetime,
    retrieval_mode: str,
    endpoint: str,
    request_parameters: Mapping[str, Any],
    response_payload: Any,
    requested_time_range: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build validated v1 envelope; source_batch_ref must survive retries."""
    if source_code not in SOURCE_REGISTRY:
        raise ValueError(f"unsupported source_code: {source_code}")
    source = SOURCE_REGISTRY[source_code]
    if source.get("status") != "active":
        raise ValueError(f"source is not active: {source_code}")
    if dataset != source["dataset"]:
        raise ValueError(
            f"dataset mismatch for {source_code}: expected {source['dataset']}"
        )
    if retrieval_mode not in {
        "latest",
        "historical",
        "realtime",
        "backfill",
        "forecast",
    }:
        raise ValueError("unsupported retrieval_mode")
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise ValueError("endpoint must be non-empty")
    if not isinstance(request_parameters, Mapping):
        raise ValueError("request_parameters must be a mapping")
    if requested_time_range is not None and not isinstance(
        requested_time_range, Mapping
    ):
        raise ValueError("requested_time_range must be a mapping or None")

    return {
        "envelope_version": ENVELOPE_VERSION,
        "source_code": source_code,
        "dataset": dataset,
        "source_batch_ref": _required_ref(source_batch_ref, "source_batch_ref"),
        "extraction_run_ref": _required_ref(extraction_run_ref, "extraction_run_ref"),
        "retrieved_at_utc": _utc(retrieved_at_utc, "retrieved_at_utc"),
        "retrieval_mode": retrieval_mode,
        "endpoint": endpoint.strip(),
        "request_parameters": dict(request_parameters),
        "requested_time_range": None
        if requested_time_range is None
        else dict(requested_time_range),
        "response_content_sha256": response_sha256(response_payload),
        "source_type": source["source_type"],
    }


def validate_source_envelope(envelope: Mapping[str, Any]) -> dict[str, Any]:
    """Fail closed on incomplete or malformed envelope records."""
    if not isinstance(envelope, Mapping):
        raise TypeError("source envelope must be a mapping")
    required = {
        "envelope_version",
        "source_code",
        "dataset",
        "source_batch_ref",
        "extraction_run_ref",
        "retrieved_at_utc",
        "retrieval_mode",
        "endpoint",
        "request_parameters",
        "requested_time_range",
        "response_content_sha256",
        "source_type",
    }
    missing = required - set(envelope)
    extra = set(envelope) - required
    if missing or extra:
        raise ValueError(
            f"source envelope fields mismatch; missing={sorted(missing)}, extra={sorted(extra)}"
        )
    if envelope["envelope_version"] != ENVELOPE_VERSION:
        raise ValueError("unsupported source envelope version")
    _required_ref(envelope["source_batch_ref"], "source_batch_ref")
    _required_ref(envelope["extraction_run_ref"], "extraction_run_ref")
    _utc(envelope["retrieved_at_utc"], "retrieved_at_utc")
    digest = envelope["response_content_sha256"]
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise ValueError("response_content_sha256 must be lowercase SHA-256 hex")
    rebuilt = build_source_envelope(
        source_code=envelope["source_code"],
        dataset=envelope["dataset"],
        source_batch_ref=envelope["source_batch_ref"],
        extraction_run_ref=envelope["extraction_run_ref"],
        retrieved_at_utc=envelope["retrieved_at_utc"],
        retrieval_mode=envelope["retrieval_mode"],
        endpoint=envelope["endpoint"],
        request_parameters=envelope["request_parameters"],
        response_payload={},
        requested_time_range=envelope["requested_time_range"],
    )
    if rebuilt["source_type"] != envelope["source_type"]:
        raise ValueError("source_type does not match canonical source registry")
    return dict(envelope)
