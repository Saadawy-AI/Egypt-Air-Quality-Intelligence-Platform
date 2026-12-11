"""Deterministic identity primitives for the future Silver DWH batch publisher.

This module is contract-only at present. Existing streaming writers are not
rewired to it until the isolated DWH publisher passes its publication gates.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any


_REQUIRED_FIELDS = {
    "dataset",
    "schema_version",
    "source_code",
    "sorted_source_batch_refs",
    "source_payload_sha256",
    "transform_version",
}
_SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def canonicalize_batch_identity(identity: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and canonicalize the six fields defined by Silver DWH v0.2."""
    if not isinstance(identity, Mapping):
        raise TypeError("batch identity must be a mapping")

    missing = _REQUIRED_FIELDS - set(identity)
    extra = set(identity) - _REQUIRED_FIELDS
    if missing or extra:
        raise ValueError(
            f"batch identity fields mismatch; missing={sorted(missing)}, "
            f"extra={sorted(extra)}"
        )

    dataset = identity["dataset"]
    source_code = identity["source_code"]
    transform_version = identity["transform_version"]
    schema_version = identity["schema_version"]
    source_refs = identity["sorted_source_batch_refs"]
    payload_sha256 = identity["source_payload_sha256"]

    for field_name, value in (
        ("dataset", dataset),
        ("source_code", source_code),
        ("transform_version", transform_version),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field_name} must be a non-empty string")

    if (
        isinstance(schema_version, bool)
        or not isinstance(schema_version, int)
        or schema_version < 1
    ):
        raise ValueError("schema_version must be a positive integer")

    if not isinstance(source_refs, list) or any(
        not isinstance(reference, Mapping) for reference in source_refs
    ):
        raise ValueError("sorted_source_batch_refs must be a list of mappings")

    if payload_sha256 is not None and (
        not isinstance(payload_sha256, str) or not _SHA256_RE.fullmatch(payload_sha256)
    ):
        raise ValueError(
            "source_payload_sha256 must be null or a 64-character SHA-256 hex digest"
        )

    canonical_refs = [
        json.loads(_canonical_json(dict(reference))) for reference in source_refs
    ]
    canonical_refs.sort(key=_canonical_json)

    return {
        "dataset": dataset.strip(),
        "schema_version": schema_version,
        "source_code": source_code.strip(),
        "sorted_source_batch_refs": canonical_refs,
        "source_payload_sha256": payload_sha256.lower() if payload_sha256 else None,
        "transform_version": transform_version.strip(),
    }


def canonical_batch_identity_json(identity: Mapping[str, Any]) -> str:
    """Return the exact canonical JSON text used as the SHA-256 input."""
    return _canonical_json(canonicalize_batch_identity(identity))


def compute_batch_id(identity: Mapping[str, Any]) -> str:
    """Return b1- plus the first 24 hex characters of the identity SHA-256."""
    canonical = canonical_batch_identity_json(identity).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()
    return f"b1-{digest[:24]}"
