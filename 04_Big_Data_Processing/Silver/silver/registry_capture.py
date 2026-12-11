"""Opt-in Spark partition writer for the PostgreSQL identity registry.

This integration primitive is intentionally not invoked by write_batch().
It must remain disabled until Gate 0, source contracts and registry ownership
are approved. Spark session timestamps are interpreted as UTC only because
the Silver session explicitly sets spark.sql.session.timeZone=UTC.
"""

from __future__ import annotations

from datetime import datetime, timezone
from functools import partial
from typing import Iterable

from ingestion.utils.postgres_identity_registry import (
    PostgresCrossBatchIdentityRegistry,
)
from ingestion.utils.registry_capture import capture_registry_partition

_REGISTRY_COLUMNS = (
    "source",
    "source_dataset",
    "record_id",
    "content_fingerprint",
    "source_batch_ref",
    "extraction_run_ref",
    "source_envelope_json",
    "event_time",
)


def _spark_row_to_registry_mapping(row) -> dict:
    """Convert a Spark Row while making its UTC session contract explicit."""
    value = row.asDict(recursive=True) if hasattr(row, "asDict") else dict(row)
    event_time = value.get("event_time")
    if not isinstance(event_time, datetime):
        raise ValueError("Spark event_time must be a datetime")
    if event_time.tzinfo is None or event_time.utcoffset() is None:
        # Spark TimestampType returns naive Python datetimes. The caller has
        # already enforced spark.sql.session.timeZone=UTC.
        event_time = event_time.replace(tzinfo=timezone.utc)
    else:
        event_time = event_time.astimezone(timezone.utc)
    value["event_time"] = event_time
    return value


def _capture_partition(
    rows: Iterable,
    *,
    dsn: str,
    observed_at_utc: str,
    chunk_size: int,
    connect_timeout: int,
    lock_timeout_ms: int,
) -> None:
    registry = PostgresCrossBatchIdentityRegistry(
        dsn, connect_timeout=connect_timeout, lock_timeout_ms=lock_timeout_ms
    )
    mappings = (_spark_row_to_registry_mapping(row) for row in rows)
    capture_registry_partition(
        mappings,
        registry,
        observed_at_utc=observed_at_utc,
        chunk_size=chunk_size,
    )


def capture_openaq_registry_observations(
    records_df,
    *,
    dsn: str,
    chunk_size: int = 500,
    connect_timeout: int = 5,
    lock_timeout_ms: int = 10_000,
) -> None:
    """Capture qualified OpenAQ rows using bounded per-partition transactions.

    This is an opt-in primitive, not part of the active streaming topology.
    Spark task failures propagate; retries replay already committed observations
    idempotently. Atomicity is per partition chunk, not per full micro-batch.
    """
    if not isinstance(dsn, str) or not dsn.strip():
        raise ValueError("an explicit PostgreSQL registry DSN is required")
    if (
        isinstance(chunk_size, bool)
        or not isinstance(chunk_size, int)
        or chunk_size <= 0
    ):
        raise ValueError("chunk_size must be a positive integer")
    if connect_timeout <= 0 or lock_timeout_ms < 0:
        raise ValueError("invalid PostgreSQL connection or lock timeout")
    session_timezone = records_df.sparkSession.conf.get("spark.sql.session.timeZone")
    if session_timezone.upper() != "UTC":
        raise ValueError("registry capture requires Spark SQL session timezone UTC")
    missing = set(_REGISTRY_COLUMNS) - set(records_df.columns)
    if missing:
        raise ValueError(
            f"registry capture is missing Silver columns: {sorted(missing)}"
        )

    observed_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    from pyspark.sql.functions import col

    qualified = records_df.filter(
        (col("source") == "openaq") & (col("source_dataset") == "openaq_measurements")
    ).select(*_REGISTRY_COLUMNS)
    writer = partial(
        _capture_partition,
        dsn=dsn.strip(),
        observed_at_utc=observed_at,
        chunk_size=chunk_size,
        connect_timeout=int(connect_timeout),
        lock_timeout_ms=int(lock_timeout_ms),
    )
    qualified.foreachPartition(writer)
