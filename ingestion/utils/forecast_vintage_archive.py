"""Immutable forecast-response snapshots and per-run manifests for research lineage.

The writer deliberately preserves the provider response and records retrieval
lineage. It does not infer a provider run ID or claim point-in-time eligibility.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

_SAFE = re.compile(r"[^A-Za-z0-9_.-]+")


def _utc(value: Any, field: str, assume_utc: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        if not assume_utc:
            raise ValueError(f"{field} must include timezone")
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _safe(value: Any) -> str:
    return _SAFE.sub("_", str(value)).strip("._") or "unknown"


def build_snapshot(source_record: Mapping[str, Any], extraction_run_ref: str) -> dict:
    """Validate a normalized source response and construct an immutable snapshot."""
    if not isinstance(source_record, Mapping):
        raise TypeError("source_record must be a mapping")
    source = source_record.get("source")
    if source not in {"open_meteo_air_quality", "open_meteo_weather"}:
        raise ValueError("unsupported forecast source")
    if not isinstance(extraction_run_ref, str) or not extraction_run_ref.strip():
        raise ValueError("extraction_run_ref is required")
    payload = source_record.get("data")
    if not isinstance(payload, Mapping) or not isinstance(
        payload.get("hourly"), Mapping
    ):
        raise ValueError("raw provider response must contain an hourly object")
    source_record_retrieved = _utc(
        source_record.get("retrieved_at_utc"), "retrieved_at_utc"
    )
    retrieved = source_record_retrieved
    times = payload["hourly"].get("time")
    if not isinstance(times, list) or not times:
        raise ValueError("hourly.time must be a non-empty list")
    request_parameters = source_record.get("request_parameters")
    if not isinstance(request_parameters, Mapping):
        raise ValueError("request_parameters are required")
    assume_utc = str(request_parameters.get("timezone", "")).upper() in {"UTC", "GMT"}
    valid_times = [_utc(item, "hourly.time[]", assume_utc=assume_utc) for item in times]
    if valid_times != sorted(valid_times) or len(valid_times) != len(set(valid_times)):
        raise ValueError("valid times must be strictly increasing and unique")
    metadata = source_record.get("provider_model_metadata")
    metadata = (
        dict(metadata)
        if isinstance(metadata, Mapping)
        else {
            "metadata_status": "not_provided",
            "metadata_binding_status": "not_available",
        }
    )
    response_metadata = source_record.get("response_metadata")
    response_metadata = (
        dict(response_metadata) if isinstance(response_metadata, Mapping) else {}
    )
    try:
        response_received = _utc(
            response_metadata.get("response_received_at_utc"),
            "response_received_at_utc",
        )
    except ValueError:
        response_received = None
    if response_received is not None:
        retrieved = response_received
    raw_response_hash = response_metadata.get("response_body_sha256")
    if not isinstance(raw_response_hash, str) or not re.fullmatch(
        r"[0-9a-f]{64}", raw_response_hash
    ):
        raw_response_hash = None
    raw_response_bytes = response_metadata.get("response_body_bytes")
    if (
        isinstance(raw_response_bytes, bool)
        or not isinstance(raw_response_bytes, int)
        or raw_response_bytes < 0
    ):
        raw_response_bytes = None
    raw_response_body_base64 = source_record.get("raw_response_body_base64")
    raw_response_body = None
    if raw_response_body_base64 is not None:
        if not isinstance(raw_response_body_base64, str):
            raise ValueError("raw_response_body_base64 must be a base64 string")
        try:
            raw_response_body = base64.b64decode(
                raw_response_body_base64, validate=True
            )
        except (ValueError, TypeError) as error:
            raise ValueError("raw response body is not valid base64") from error
        if (
            raw_response_hash is None
            or hashlib.sha256(raw_response_body).hexdigest() != raw_response_hash
        ):
            raise ValueError("raw response body does not match its SHA-256 metadata")
        if raw_response_bytes is None or len(raw_response_body) != raw_response_bytes:
            raise ValueError("raw response body length does not match HTTP metadata")
    response_hash = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
    identity = {
        "source": source,
        "governorate": source_record.get("governorate"),
        "retrieved_at_utc": retrieved,
        "extraction_run_ref": extraction_run_ref.strip(),
        "response_content_sha256": response_hash,
        "raw_response_body_sha256": raw_response_hash,
    }
    snapshot_id = hashlib.sha256(_canonical_bytes(identity)).hexdigest()

    # A metadata endpoint's latest run is not bound to this response. PIT status
    # requires both exact HTTP-response capture and provider run metadata bound
    # to that same response, with initialization/availability no later than retrieval.
    pit_reasons = []
    if response_metadata.get("binding_status") != "bound_to_exact_http_response":
        pit_reasons.append("exact_http_response_metadata_missing")
    if response_received is None:
        pit_reasons.append("http_response_received_time_missing_or_invalid")
    if raw_response_hash is None:
        pit_reasons.append("raw_http_response_body_hash_missing")
    if raw_response_body is None:
        pit_reasons.append("raw_http_response_body_bytes_missing")
    if metadata.get("metadata_status") != "available":
        pit_reasons.append("provider_model_metadata_unavailable")
    if metadata.get("metadata_binding_status") != "bound_to_response":
        pit_reasons.append("provider_run_metadata_not_bound_to_exact_response")
    if not metadata.get("provider_run_id"):
        pit_reasons.append("provider_run_id_missing")
    try:
        initialization = _utc(
            metadata.get("provider_run_initialisation_utc"),
            "provider_run_initialisation_utc",
        )
    except ValueError:
        initialization = None
        pit_reasons.append("provider_run_initialisation_missing_or_invalid")
    try:
        available = _utc(
            metadata.get("provider_run_available_at_utc"),
            "provider_run_available_at_utc",
        )
    except ValueError:
        available = None
        pit_reasons.append("provider_run_available_at_missing_or_invalid")
    if initialization and initialization > retrieved:
        pit_reasons.append("provider_run_initialised_after_response_retrieval")
    if available and available > retrieved:
        pit_reasons.append("provider_run_became_available_after_response_retrieval")

    return {
        "snapshot_schema_version": "1.3",
        "snapshot_id": snapshot_id,
        "source": source,
        "governorate": source_record.get("governorate"),
        "latitude": source_record.get("latitude"),
        "longitude": source_record.get("longitude"),
        "endpoint": source_record.get("endpoint"),
        "request_parameters": dict(request_parameters),
        "retrieved_at_utc": retrieved,
        "source_record_retrieved_at_utc": source_record_retrieved,
        "prediction_origin_utc": retrieved,
        "extraction_run_ref": extraction_run_ref.strip(),
        "response_metadata": response_metadata,
        "provider_model_metadata_observed": metadata,
        "valid_time_start_utc": valid_times[0],
        "valid_time_end_utc": valid_times[-1],
        "valid_time_count": len(valid_times),
        "response_content_sha256": response_hash,
        "raw_response_body_sha256": raw_response_hash,
        "raw_response_body_bytes": raw_response_bytes,
        "raw_response_body_encoding": "base64"
        if raw_response_body is not None
        else None,
        "raw_response_body_base64": raw_response_body_base64
        if raw_response_body is not None
        else None,
        "point_in_time_eligible": not pit_reasons,
        "point_in_time_block_reasons": pit_reasons,
        "raw_response": payload,
    }


def write_snapshot(
    source_record: Mapping[str, Any], archive_root: str | Path, extraction_run_ref: str
) -> Path:
    """Create one immutable snapshot atomically; never overwrite an existing ID."""
    snapshot = build_snapshot(source_record, extraction_run_ref)
    root = Path(archive_root)
    day = snapshot["retrieved_at_utc"][:10]
    folder = (
        root
        / f"source={_safe(snapshot['source'])}"
        / f"governorate={_safe(snapshot['governorate'])}"
        / f"retrieval_date={day}"
    )
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / f"snapshot-{snapshot['snapshot_id']}.json"
    encoded = _canonical_bytes(snapshot) + b"\n"
    fd, temp_name = tempfile.mkstemp(
        prefix=".snapshot-", suffix=".tmp", dir=str(folder)
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        # Hard-link creation is exclusive: an existing immutable ID is never replaced.
        try:
            os.link(temp_name, destination)
        except FileExistsError:
            existing = destination.read_bytes()
            if existing != encoded:
                raise RuntimeError(
                    "snapshot ID collision or immutable artifact conflict"
                )
        return destination
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass


def write_archive_manifest(archive_root: str | Path, extraction_run_ref: str) -> Path:
    """Write an atomic, per-extraction manifest for immutable response snapshots."""
    if not isinstance(extraction_run_ref, str) or not extraction_run_ref.strip():
        raise ValueError("extraction_run_ref is required")
    root = Path(archive_root)
    root.mkdir(parents=True, exist_ok=True)
    snapshots = []
    for path in sorted(root.rglob("snapshot-*.json")):
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        if snapshot.get("extraction_run_ref") != extraction_run_ref:
            continue
        encoded = path.read_bytes()
        snapshots.append(
            {
                "relative_path": path.relative_to(root).as_posix(),
                "file_size_bytes": len(encoded),
                "file_sha256": hashlib.sha256(encoded).hexdigest(),
                "snapshot_id": snapshot.get("snapshot_id"),
                "source": snapshot.get("source"),
                "governorate": snapshot.get("governorate"),
                "retrieved_at_utc": snapshot.get("retrieved_at_utc"),
                "response_content_sha256": snapshot.get("response_content_sha256"),
                "raw_response_body_sha256": snapshot.get("raw_response_body_sha256"),
                "raw_response_body_preserved": bool(
                    snapshot.get("raw_response_body_base64")
                ),
                "point_in_time_eligible": bool(snapshot.get("point_in_time_eligible")),
                "point_in_time_block_reasons": snapshot.get(
                    "point_in_time_block_reasons", []
                ),
            }
        )
    source_counts: dict[str, int] = {}
    governorates = set()
    block_reason_counts: dict[str, int] = {}
    for item in snapshots:
        source_counts[item["source"]] = source_counts.get(item["source"], 0) + 1
        governorates.add(item["governorate"])
        for reason in item["point_in_time_block_reasons"]:
            block_reason_counts[reason] = block_reason_counts.get(reason, 0) + 1
    retrieved = sorted(
        item["retrieved_at_utc"] for item in snapshots if item["retrieved_at_utc"]
    )
    eligible_count = sum(item["point_in_time_eligible"] for item in snapshots)
    preserved_count = sum(item["raw_response_body_preserved"] for item in snapshots)
    manifest = {
        "manifest_schema_version": "1.0",
        "archive_status": (
            "PIT_CANDIDATE_REQUIRES_EXTERNAL_REVIEW"
            if snapshots and eligible_count == len(snapshots)
            else "CAPTURED_NOT_PIT_ELIGIBLE"
        ),
        "extraction_run_ref": extraction_run_ref.strip(),
        "snapshot_count": len(snapshots),
        "source_counts": source_counts,
        "governorate_count": len(governorates),
        "governorates": sorted(governorates),
        "retrieved_at_start_utc": retrieved[0] if retrieved else None,
        "retrieved_at_end_utc": retrieved[-1] if retrieved else None,
        "raw_http_body_preserved_count": preserved_count,
        "point_in_time_eligible_count": eligible_count,
        "provider_availability_verified_count": eligible_count,
        "point_in_time_block_reason_counts": block_reason_counts,
        "snapshots": snapshots,
    }
    run_hash = hashlib.sha256(extraction_run_ref.encode("utf-8")).hexdigest()[:12]
    destination = root / f"manifest-{run_hash}.json"
    encoded = _canonical_bytes(manifest) + b"\n"
    fd, temp_name = tempfile.mkstemp(prefix=".manifest-", suffix=".tmp", dir=str(root))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, destination)
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
    return destination
