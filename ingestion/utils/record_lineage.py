"""Record-level lineage sidecar primitives."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


LINEAGE_SCHEMA_VERSION = "1.0"


def build_lineage_event(
    *,
    bronze_record: Mapping[str, Any],
    source_batch: Mapping[str, Any],
    delivery: Mapping[str, Any] | None,
    measurement_identity: str,
    content_fingerprint: str,
    silver_reference: Mapping[str, Any],
) -> dict[str, Any]:
    delivery = delivery or {
        "transport": "historical_backfill",
        "topic": None,
        "partition": None,
        "offset": None,
        "kafka_timestamp_utc": None,
    }
    return {
        "lineage_schema_version": LINEAGE_SCHEMA_VERSION,
        "bronze_record": dict(bronze_record),
        "source_batch": dict(source_batch),
        "delivery": dict(delivery),
        "measurement_identity": measurement_identity,
        "content_fingerprint": content_fingerprint,
        "silver_fact_record": dict(silver_reference),
        "recorded_at_utc": datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z"),
    }


def append_lineage_sidecar(directory: Path, event: Mapping[str, Any]) -> Path:
    directory.mkdir(parents=True, exist_ok=False)
    path = directory / "lineage.jsonl"
    with path.open("x", encoding="utf-8") as sink:
        sink.write(json.dumps(dict(event), ensure_ascii=False, sort_keys=True) + "\n")
    return path
