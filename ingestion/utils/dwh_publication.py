"""Helpers for manifest-gated local Silver DWH publication."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
from typing import Mapping


_SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_committed_manifest(manifest: Mapping) -> None:
    required = {
        "manifest_version",
        "batch_id",
        "idempotency_key",
        "dataset",
        "schema_version",
        "created_at_utc",
        "source",
        "event_time_range",
        "counts",
        "files",
        "quality_gates",
        "publication",
    }
    if not isinstance(manifest, Mapping):
        raise ValueError("manifest must be a mapping")
    missing = required - set(manifest)
    if missing:
        raise ValueError(f"manifest missing fields: {sorted(missing)}")
    if manifest["manifest_version"] != "0.1":
        raise ValueError("unsupported manifest version")
    if not isinstance(manifest["batch_id"], str) or not manifest["batch_id"].strip():
        raise ValueError("batch_id must be a non-empty string")
    if (
        not isinstance(manifest["idempotency_key"], str)
        or not manifest["idempotency_key"].strip()
    ):
        raise ValueError("idempotency_key must be a non-empty string")
    if manifest["publication"] != {
        "status": "COMMITTED",
        "commit_protocol": "manifest_written_last",
    }:
        raise ValueError("manifest is not committed with manifest_written_last")
    files = manifest["files"]
    if not isinstance(files, list) or not files:
        raise ValueError("manifest must list at least one file")
    seen_paths: set[str] = set()
    for item in files:
        if not isinstance(item, Mapping):
            raise ValueError("each manifest file entry must be a mapping")
        path = item.get("path")
        if not isinstance(path, str) or not path:
            raise ValueError("manifest file path must be a non-empty string")
        relative = PurePosixPath(path)
        if relative.is_absolute() or ".." in relative.parts or "\\" in path:
            raise ValueError(f"unsafe manifest file path: {path}")
        if path in seen_paths:
            raise ValueError(f"duplicate manifest file path: {path}")
        seen_paths.add(path)
        if not isinstance(item.get("row_count"), int) or item["row_count"] < 0:
            raise ValueError(f"invalid row_count for {path}")
        if not isinstance(item.get("size_bytes"), int) or item["size_bytes"] <= 0:
            raise ValueError(f"invalid size_bytes for {path}")
        if not isinstance(item.get("sha256"), str) or not _SHA256_RE.fullmatch(
            item["sha256"]
        ):
            raise ValueError(f"invalid SHA-256 for {path}")
    gates = manifest["quality_gates"]
    if not isinstance(gates, list) or not gates:
        raise ValueError("manifest must contain quality gates")
    failed = [
        gate.get("check_id", "<unknown>")
        for gate in gates
        if not isinstance(gate, Mapping) or gate.get("status") != "PASS"
    ]
    if failed:
        raise ValueError(f"manifest contains non-passing quality gates: {failed}")


def verify_manifest_files(directory: Path, manifest: Mapping) -> None:
    """Verify every committed file's safe path, byte size and SHA-256."""
    root = directory.resolve()
    for item in manifest["files"]:
        relative = PurePosixPath(item["path"])
        candidate = root.joinpath(*relative.parts)
        resolved = candidate.resolve()
        if root not in resolved.parents:
            raise ValueError(
                f"manifest path escapes publication directory: {item['path']}"
            )
        if not resolved.is_file():
            raise FileNotFoundError(f"manifest file does not exist: {item['path']}")
        actual_size = resolved.stat().st_size
        if actual_size != item["size_bytes"]:
            raise ValueError(
                f"manifest size mismatch for {item['path']}: "
                f"expected={item['size_bytes']}, actual={actual_size}"
            )
        actual_hash = sha256_file(resolved)
        if actual_hash.lower() != item["sha256"].lower():
            raise ValueError(f"manifest SHA-256 mismatch for {item['path']}")


def publish_manifest_last(
    staging_directory: Path,
    final_directory: Path,
    manifest: Mapping,
) -> Path:
    """Publish a staging directory only after every file passes integrity checks."""
    if final_directory.exists():
        raise FileExistsError(f"refusing to overwrite final batch: {final_directory}")
    if not staging_directory.is_dir():
        raise FileNotFoundError(staging_directory)

    validate_committed_manifest(manifest)
    verify_manifest_files(staging_directory, manifest)
    manifest_path = staging_directory / "manifest.json"
    temporary = staging_directory / ".manifest.json.tmp"
    with temporary.open("x", encoding="utf-8") as sink:
        json.dump(manifest, sink, ensure_ascii=False, sort_keys=True)
        sink.flush()
        os.fsync(sink.fileno())
    os.replace(temporary, manifest_path)
    final_directory.parent.mkdir(parents=True, exist_ok=True)
    os.rename(staging_directory, final_directory)
    return final_directory
