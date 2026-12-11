"""Extract Open-Meteo response/vintage metadata without promoting unbound fields."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Mapping

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _parse_utc(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _hourly_units(
    source_record: Mapping[str, Any], metadata: Mapping[str, Any]
) -> dict:
    data = _mapping(source_record.get("data"))
    direct = _mapping(data.get("hourly_units"))
    if direct:
        return dict(direct)
    encoded = metadata.get("hourly_units_json")
    if isinstance(encoded, str):
        try:
            decoded = json.loads(encoded)
        except json.JSONDecodeError:
            return {}
        return decoded if isinstance(decoded, dict) else {}
    return {}


def extract_open_meteo_vintage_metadata(
    source_record: Mapping[str, Any],
    *,
    ingestion_observed_at_utc: Any = None,
) -> dict[str, Any]:
    """Normalize lineage fields; only exact-response-bound provider metadata can verify availability."""
    metadata = _mapping(source_record.get("metadata"))
    response_metadata = _mapping(
        source_record.get("response_metadata") or metadata.get("http_response_metadata")
    )
    provider_metadata = _mapping(
        source_record.get("provider_model_metadata")
        or metadata.get("provider_model_metadata_observed")
    )

    retrieved_value = source_record.get("retrieved_at_utc") or metadata.get(
        "retrieved_at_utc"
    )
    retrieved = _parse_utc(retrieved_value)
    ingestion_value = (
        ingestion_observed_at_utc
        or source_record.get("ingested_at")
        or metadata.get("ingested_at")
    )
    ingestion_observed = _parse_utc(ingestion_value)

    response_bound = (
        response_metadata.get("binding_status") == "bound_to_exact_http_response"
    )
    provider_bound = (
        provider_metadata.get("metadata_binding_status") == "bound_to_response"
    )
    run_id = provider_metadata.get("provider_run_id") if provider_bound else None
    model_code = (
        provider_metadata.get("provider_model_code")
        or metadata.get("provider_model")
        or source_record.get("model")
    )
    initialization_value = provider_metadata.get("provider_run_initialisation_utc")
    available_value = provider_metadata.get("provider_run_available_at_utc")
    initialization = _parse_utc(initialization_value)
    available = _parse_utc(available_value)

    verified = bool(
        response_bound
        and provider_bound
        and run_id
        and retrieved
        and initialization
        and available
        and initialization <= retrieved
        and available <= retrieved
    )
    raw_sha = response_metadata.get("response_body_sha256")
    if not isinstance(raw_sha, str) or not _SHA256.fullmatch(raw_sha):
        raw_sha = None

    return {
        "retrieved_at_utc": retrieved.isoformat().replace("+00:00", "Z")
        if retrieved
        else None,
        "ingestion_observed_at_utc": (
            ingestion_observed.isoformat().replace("+00:00", "Z")
            if ingestion_observed
            else None
        ),
        "available_at_utc": (
            available.isoformat().replace("+00:00", "Z")
            if verified and available
            else None
        ),
        "availability_verified": verified,
        "model_code": model_code,
        "model_run_id": run_id if verified else None,
        "provider_run_initialisation_utc_observed": (
            initialization.isoformat().replace("+00:00", "Z")
            if initialization
            else None
        ),
        "provider_run_available_at_utc_observed": (
            available.isoformat().replace("+00:00", "Z") if available else None
        ),
        "provider_metadata_binding_status": provider_metadata.get(
            "metadata_binding_status", "not_available"
        ),
        "http_response_binding_status": response_metadata.get(
            "binding_status", "not_available"
        ),
        "http_status": response_metadata.get("http_status"),
        "response_received_at_utc": response_metadata.get("response_received_at_utc"),
        "response_date_header": _mapping(
            response_metadata.get("response_headers_allowlisted")
        ).get("date"),
        "response_etag": _mapping(
            response_metadata.get("response_headers_allowlisted")
        ).get("etag"),
        "raw_sha256": raw_sha,
        "raw_response_bytes": response_metadata.get("response_body_bytes"),
        "hourly_units": _hourly_units(source_record, metadata),
    }
