"""Bounded, fail-closed capture of qualified source observations.

This module is an opt-in integration primitive. It is deliberately not called
from Spark streaming or Airflow until the source contracts and Gate 0 are approved.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timezone

from ingestion.utils.registry_observation import build_registry_observation


def capture_registry_partition(
    records: Iterable[Mapping],
    registry,
    *,
    observed_at_utc: str | datetime,
    chunk_size: int = 500,
) -> dict[str, int]:
    """Register one Spark partition in bounded DB transactions.

    A partition can commit several chunks; atomicity is per chunk, not per
    Spark micro-batch. If a later chunk fails, the exception is propagated so
    the Spark task fails and is retried. Earlier commits are safe to replay
    because the registry observation key is idempotent.
    """
    if (
        isinstance(chunk_size, bool)
        or not isinstance(chunk_size, int)
        or chunk_size <= 0
    ):
        raise ValueError("chunk_size must be a positive integer")
    if isinstance(observed_at_utc, datetime):
        if observed_at_utc.tzinfo is None or observed_at_utc.utcoffset() is None:
            raise ValueError("observed_at_utc must be timezone-aware")
        observed_at = observed_at_utc.astimezone(timezone.utc)
    elif isinstance(observed_at_utc, str) and observed_at_utc.strip():
        observed_at = observed_at_utc
    else:
        raise ValueError("observed_at_utc must be timezone-aware ISO text or datetime")

    total = 0
    status_counts: dict[str, int] = {}
    pending = []

    def flush() -> None:
        nonlocal total, pending
        if not pending:
            return
        # Validate the entire chunk before opening its database transaction.
        prepared = [
            build_registry_observation(record, observed_at_utc=observed_at)
            for record in pending
        ]
        results = registry.register_batch(prepared)
        if len(results) != len(prepared):
            raise RuntimeError(
                "identity registry returned a result count different from its input chunk"
            )
        for result in results:
            status = result.get("status")
            if not isinstance(status, str) or not status:
                raise RuntimeError(
                    "identity registry returned a result without a status"
                )
            status_counts[status] = status_counts.get(status, 0) + 1
        total += len(prepared)
        pending = []

    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError("registry partition rows must be mappings")
        pending.append(record)
        if len(pending) >= chunk_size:
            flush()
    flush()
    return {"registered_observations": total, **status_counts}
