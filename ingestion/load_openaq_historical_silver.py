"""Load an exported OpenAQ PM2.5 history into the Silver lake.

The loader is dry-run by default. It writes one immutable, uniquely named
Silver directory only when --write is supplied. Incoming rows are compared
with published content: exact duplicates, conflicts and invalid rows are
written to a quarantine audit file instead of being silently dropped.
"""

import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from ingestion.utils.measurement_identity import identify
from ingestion.utils.source_envelope import validate_source_envelope


SILVER_SCHEMA = pa.schema(
    [
        pa.field("record_id", pa.string()),
        pa.field("schema_version", pa.string()),
        pa.field("source", pa.string()),
        pa.field("country_code", pa.string()),
        pa.field("governorate", pa.string()),
        pa.field("governorate_ar", pa.string()),
        pa.field("latitude", pa.float64()),
        pa.field("longitude", pa.float64()),
        pa.field("timestamp", pa.string()),
        pa.field("event_time", pa.timestamp("us")),
        pa.field("data", pa.map_(pa.string(), pa.string())),
        pa.field("metadata", pa.map_(pa.string(), pa.string())),
        pa.field("topic", pa.string()),
        pa.field("partition", pa.int32()),
        pa.field("offset", pa.int64()),
        pa.field("kafka_key", pa.string()),
        pa.field("kafka_timestamp", pa.timestamp("us")),
        pa.field("ingestion_timestamp", pa.timestamp("us")),
        pa.field("ingestion_date", pa.date32()),
        pa.field("batch_id", pa.string()),
        pa.field("source_batch_ref", pa.string()),
        pa.field("extraction_run_ref", pa.string()),
        pa.field("source_envelope_version", pa.string()),
        pa.field("source_dataset", pa.string()),
        pa.field("source_type", pa.string()),
        pa.field("source_endpoint", pa.string()),
        pa.field("retrieved_at_utc", pa.timestamp("us")),
        pa.field("response_content_sha256", pa.string()),
        pa.field("retrieval_mode", pa.string()),
        pa.field("source_envelope_json", pa.string()),
        pa.field("measurement_identity", pa.string()),
        pa.field("content_fingerprint", pa.string()),
    ]
)


def utc_naive(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def source_envelope_for_record(record):
    """Validate and return optional source-envelope metadata for a Silver row."""
    metadata = record.get("metadata") or {}
    if not isinstance(metadata, dict):
        raise ValueError("record metadata must be an object")
    raw_envelope = metadata.get("source_envelope_json")
    flattened_fields = (
        "source_batch_ref",
        "extraction_run_ref",
        "source_envelope_version",
        "retrieved_at_utc",
        "response_content_sha256",
        "retrieval_mode",
    )
    has_flattened = any(metadata.get(field) is not None for field in flattened_fields)
    if raw_envelope is None:
        if has_flattened:
            raise ValueError(
                "partial source lineage exists without source_envelope_json"
            )
        return None
    if not isinstance(raw_envelope, str):
        raise ValueError("source_envelope_json must be a JSON string")
    try:
        envelope = validate_source_envelope(json.loads(raw_envelope))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid source envelope: {exc}") from exc

    if envelope["source_code"] != record.get("source"):
        raise ValueError("source envelope source_code does not match the record")
    if envelope["dataset"] != "openaq_measurements":
        raise ValueError("historical OpenAQ record has an unexpected source dataset")
    expected_flattened = {
        "source_batch_ref": envelope["source_batch_ref"],
        "extraction_run_ref": envelope["extraction_run_ref"],
        "source_envelope_version": envelope["envelope_version"],
        "retrieved_at_utc": envelope["retrieved_at_utc"],
        "response_content_sha256": envelope["response_content_sha256"],
        "retrieval_mode": envelope["retrieval_mode"],
    }
    for field, expected in expected_flattened.items():
        actual = metadata.get(field)
        if actual is not None and str(actual) != str(expected):
            raise ValueError(f"{field} disagrees with source_envelope_json")
    return envelope


def read_jsonl(path):
    records = []
    with Path(path).open("r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if not record.get("record_id"):
                    metadata = record.get("metadata") or {}
                    data = record.get("data") or {}
                    sensor_id = metadata.get("sensor_id")
                    pollutant = data.get("pollutant")
                    timestamp = record.get("timestamp")
                    if not all((sensor_id, pollutant, timestamp)):
                        raise ValueError(
                            f"Historical record at line {line_number} cannot form a stable record_id."
                        )
                    identity, _fingerprint = identify(record)
                    record["record_id"] = identity
                records.append(record)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSONL record at line {line_number}."
                ) from exc
    return records


def published_index(silver_root):
    """Index published rows by measurement identity and legacy record_id.

    Files are read one by one, and an unreadable file stops the load: skipping
    it could let an already-published measurement be accepted again.
    """
    root = Path(silver_root)
    identities, record_ids = {}, {}
    columns = [
        "record_id",
        "source",
        "timestamp",
        "event_time",
        "data",
        "metadata",
        "latitude",
        "longitude",
    ]
    for path in sorted(root.rglob("*.parquet")):
        if any(part.startswith(("_", ".")) for part in path.relative_to(root).parts):
            continue
        for row in pq.ParquetFile(path).read(columns=columns).to_pylist():
            row["data"] = dict(row["data"] or [])
            row["metadata"] = dict(row["metadata"] or [])
            try:
                identity, fingerprint = identify(row, row["event_time"])
            except ValueError:
                identity, fingerprint = None, None
            if identity:
                identities.setdefault(identity, set()).add(fingerprint)
            record_ids.setdefault(row["record_id"], set()).add((identity, fingerprint))
    return identities, record_ids


def classify_records(records, published=({}, {})):
    """Split records into accepted rows and audited rejects, before dedup.

    Every variant of a conflicting identity is quarantined, so the outcome
    does not depend on input order. Published rows are never changed.
    """
    identities, record_ids = published
    audit, keyed, variants, id_owners = [], [], {}, {}
    for record in records:
        try:
            source_envelope_for_record(record)
            identity, fingerprint = identify(record)
        except ValueError as exc:
            audit.append(
                {"classification": "invalid", "reason": str(exc), "record": record}
            )
            continue
        keyed.append((identity, fingerprint, record))
        variants.setdefault(identity, set()).add(fingerprint)
        id_owners.setdefault(record.get("record_id"), set()).add(identity)

    accepted, seen = [], set()
    for identity, fingerprint, record in keyed:
        record_id = record.get("record_id")
        known = identities.get(identity)
        if not record_id:
            kind, reason = "invalid", "missing record_id"
        elif len(variants[identity]) > 1 or len(id_owners[record_id]) > 1:
            kind, reason = "conflict", "conflicts within input"
        elif known is not None and known != {fingerprint}:
            kind, reason = "conflict", "differs from published Silver"
        elif known is None and record_id in record_ids:
            kind, reason = "conflict", "record_id already published for other content"
        elif known is not None or identity in seen:
            kind, reason = "exact_duplicate", "same identity and content"
        else:
            seen.add(identity)
            accepted.append(record)
            continue
        audit.append(
            {
                "classification": kind,
                "reason": reason,
                "measurement_identity": identity,
                "content_fingerprint": fingerprint,
                "record": record,
            }
        )
    return accepted, audit


def build_table(records, batch_id):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = []
    for record in records:
        try:
            measurement_identity, content_fingerprint = identify(record)
        except ValueError:
            measurement_identity, content_fingerprint = None, None
        envelope = source_envelope_for_record(record)
        rows.append(
            {
                "record_id": record["record_id"],
                "schema_version": record.get("schema_version"),
                "source": record.get("source"),
                "country_code": record.get("country_code"),
                "governorate": record.get("governorate"),
                "governorate_ar": record.get("governorate_ar"),
                "latitude": record.get("latitude"),
                "longitude": record.get("longitude"),
                "timestamp": record["timestamp"],
                "event_time": utc_naive(record["timestamp"]),
                "data": [
                    (str(key), None if value is None else str(value))
                    for key, value in (record.get("data") or {}).items()
                ],
                "metadata": [
                    (str(key), None if value is None else str(value))
                    for key, value in (record.get("metadata") or {}).items()
                ],
                "topic": "openaq-measurements",
                "partition": None,
                "offset": None,
                "kafka_key": None,
                "kafka_timestamp": None,
                "ingestion_timestamp": now,
                "ingestion_date": now.date(),
                "batch_id": batch_id,
                "source_batch_ref": envelope.get("source_batch_ref")
                if envelope
                else None,
                "extraction_run_ref": envelope.get("extraction_run_ref")
                if envelope
                else None,
                "source_envelope_version": envelope.get("envelope_version")
                if envelope
                else None,
                "source_dataset": envelope.get("dataset") if envelope else None,
                "source_type": envelope.get("source_type") if envelope else None,
                "source_endpoint": envelope.get("endpoint") if envelope else None,
                "retrieved_at_utc": (
                    utc_naive(envelope["retrieved_at_utc"]) if envelope else None
                ),
                "response_content_sha256": (
                    envelope.get("response_content_sha256") if envelope else None
                ),
                "retrieval_mode": envelope.get("retrieval_mode") if envelope else None,
                "source_envelope_json": (
                    json.dumps(
                        envelope,
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    if envelope
                    else None
                ),
                "measurement_identity": measurement_identity,
                "content_fingerprint": content_fingerprint,
            }
        )
    return pa.Table.from_pylist(rows, schema=SILVER_SCHEMA)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument(
        "--silver-root",
        type=Path,
        default=Path("/opt/project-data/silver/openaq_measurements"),
    )
    parser.add_argument(
        "--batch-id",
        default="historical_backfill_v1",
        help="Unique Silver subdirectory identifier; never reuse an existing ID.",
    )
    parser.add_argument("--quarantine-root", type=Path, default=None)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the new immutable Silver batch. Default is a dry-run.",
    )
    args = parser.parse_args()

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.batch_id):
        parser.error("--batch-id must be a non-empty directory-safe identifier.")

    output_dir = args.silver_root / f"batch_id={args.batch_id}"
    quarantine_root = args.quarantine_root or (
        args.silver_root.parent.parent / "quarantine" / "openaq_historical"
    )
    audit_dir = quarantine_root / f"batch_id={args.batch_id}"
    if args.write and (output_dir.exists() or audit_dir.exists()):
        parser.error(f"Refusing to overwrite existing batch: {args.batch_id}")

    records = read_jsonl(args.input)
    accepted, audit = classify_records(records, published_index(args.silver_root))
    table = build_table(accepted, args.batch_id)
    counts = Counter(entry["classification"] for entry in audit)

    print(
        {
            "input_records": len(records),
            "accepted": table.num_rows,
            "exact_duplicates": counts["exact_duplicate"],
            "conflicts": counts["conflict"],
            "invalid": counts["invalid"],
            "batch_id": args.batch_id,
            "write_enabled": args.write,
            "output_dir": str(output_dir),
            "audit_dir": str(audit_dir),
        }
    )

    if not args.write:
        return

    # The audit is written first so rejects are never lost after a publish.
    if audit:
        audit_dir.mkdir(parents=True, exist_ok=False)
        with (audit_dir / "audit.jsonl").open("w", encoding="utf-8") as sink:
            for entry in audit:
                sink.write(
                    json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\\n"
                )

    if table.num_rows == 0:
        return

    output_dir.mkdir(parents=True, exist_ok=False)
    pq.write_table(
        table,
        output_dir / "part-00000.parquet",
        compression="snappy",
    )
    print({"written_rows": table.num_rows, "output": str(output_dir)})


if __name__ == "__main__":
    main()
