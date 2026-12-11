"""PostgreSQL shared backend for cross-batch source identity registration.

This adapter is intentionally not wired into production ingestion. It requires
an explicitly supplied DSN and an approved identity_registry schema.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Iterable, Mapping

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_VALID_STATUSES = {
    "NEW_IDENTITY",
    "SAME_BATCH_REPLAY",
    "DUPLICATE_SAME_CONTENT_CROSS_BATCH",
    "CONTENT_CONFLICT_SAME_BATCH",
    "CONTENT_CONFLICT_CROSS_BATCH",
}


def _required_text(record: Mapping, key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value.strip()


def _utc_datetime(value: str | datetime | None, *, default_now: bool = False):
    if value is None:
        if default_now:
            return datetime.now(timezone.utc)
        return None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        raw = value.strip().replace("Z", "+00:00")
        if not raw:
            raise ValueError("timestamp must be non-empty")
        parsed = datetime.fromisoformat(raw)
    else:
        raise ValueError("timestamp must be an ISO timestamp or datetime")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include an explicit UTC offset")
    return parsed.astimezone(timezone.utc)


class PostgresCrossBatchIdentityRegistry:
    """Transactional PostgreSQL implementation; one transaction per input batch."""

    def __init__(
        self, dsn: str, *, connect_timeout: int = 5, lock_timeout_ms: int = 10_000
    ):
        if not isinstance(dsn, str) or not dsn.strip():
            raise ValueError("dsn must be a non-empty PostgreSQL connection string")
        if connect_timeout <= 0 or lock_timeout_ms < 0:
            raise ValueError(
                "connect_timeout must be positive and lock_timeout_ms non-negative"
            )
        self.dsn = dsn
        self.connect_timeout = int(connect_timeout)
        self.lock_timeout_ms = int(lock_timeout_ms)

    def _connect(self):
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("PostgreSQL registry requires psycopg 3") from exc
        return psycopg.connect(self.dsn, connect_timeout=self.connect_timeout)

    def register_batch(self, records: Iterable[Mapping]) -> list[dict]:
        """Atomically register validated records; conflicting fingerprints are retained."""
        prepared = []
        for index, record in enumerate(records):
            if not isinstance(record, Mapping):
                raise ValueError("each registry record must be a mapping")
            dataset = _required_text(record, "dataset")
            record_id = _required_text(record, "record_id")
            fingerprint = _required_text(record, "content_fingerprint")
            if not _SHA256_RE.fullmatch(fingerprint):
                raise ValueError(
                    "content_fingerprint must be a lowercase SHA-256 hex digest"
                )
            prepared.append(
                {
                    "index": index,
                    "dataset": dataset,
                    "record_id": record_id,
                    "fingerprint": fingerprint,
                    "batch_ref": _required_text(record, "batch_ref"),
                    "source_code": _required_text(record, "source_code"),
                    "event_time": _utc_datetime(record.get("event_time_utc")),
                    "observed_at": _utc_datetime(
                        record.get("observed_at_utc"), default_now=True
                    ),
                }
            )

        results = [None] * len(prepared)
        ordered = sorted(
            prepared,
            key=lambda item: (item["dataset"], item["record_id"], item["index"]),
        )
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('lock_timeout', %s, true)",
                    (f"{self.lock_timeout_ms}ms",),
                )
                for item in ordered:
                    dataset = item["dataset"]
                    record_id = item["record_id"]
                    fingerprint = item["fingerprint"]
                    batch_ref = item["batch_ref"]
                    observed = item["observed_at"]

                    cursor.execute(
                        """
                        INSERT INTO identity_registry.identity (
                            dataset_code, source_record_id, source_code,
                            canonical_event_time_utc, first_seen_at, last_seen_at
                        ) VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (dataset_code, source_record_id) DO NOTHING
                        RETURNING 1
                        """,
                        (
                            dataset,
                            record_id,
                            item["source_code"],
                            item["event_time"],
                            observed,
                            observed,
                        ),
                    )
                    is_new_identity = cursor.fetchone() is not None
                    cursor.execute(
                        """
                        SELECT source_code, canonical_event_time_utc
                        FROM identity_registry.identity
                        WHERE dataset_code = %s AND source_record_id = %s
                        FOR UPDATE
                        """,
                        (dataset, record_id),
                    )
                    identity = cursor.fetchone()
                    if identity is None:
                        raise RuntimeError(
                            "identity row disappeared while holding registration transaction"
                        )
                    if (
                        identity[0] != item["source_code"]
                        or identity[1] != item["event_time"]
                    ):
                        raise ValueError(
                            f"identity contract drift for {dataset}/{record_id}: "
                            "source_code or event_time_utc changed"
                        )

                    if is_new_identity:
                        status = "NEW_IDENTITY"
                    else:
                        cursor.execute(
                            """
                            SELECT EXISTS (
                                SELECT 1 FROM identity_registry.fingerprint
                                WHERE dataset_code=%s AND source_record_id=%s
                                  AND content_sha256=%s
                            )
                            """,
                            (dataset, record_id, fingerprint),
                        )
                        same_fingerprint = cursor.fetchone()[0]
                        cursor.execute(
                            """
                            SELECT EXISTS (
                                SELECT 1 FROM identity_registry.batch_observation
                                WHERE dataset_code=%s AND source_record_id=%s
                                  AND content_sha256=%s AND source_batch_ref=%s
                            )
                            """,
                            (dataset, record_id, fingerprint, batch_ref),
                        )
                        exact_observation = cursor.fetchone()[0]
                        cursor.execute(
                            """
                            SELECT EXISTS (
                                SELECT 1 FROM identity_registry.batch_observation
                                WHERE dataset_code=%s AND source_record_id=%s
                                  AND source_batch_ref=%s
                            )
                            """,
                            (dataset, record_id, batch_ref),
                        )
                        same_batch = cursor.fetchone()[0]

                        if exact_observation:
                            status = "SAME_BATCH_REPLAY"
                        elif same_batch:
                            status = "CONTENT_CONFLICT_SAME_BATCH"
                        elif same_fingerprint:
                            status = "DUPLICATE_SAME_CONTENT_CROSS_BATCH"
                        else:
                            status = "CONTENT_CONFLICT_CROSS_BATCH"

                    cursor.execute(
                        """
                        INSERT INTO identity_registry.fingerprint (
                            dataset_code, source_record_id, content_sha256,
                            first_seen_at, last_seen_at
                        ) VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (dataset_code, source_record_id, content_sha256)
                        DO NOTHING
                        """,
                        (dataset, record_id, fingerprint, observed, observed),
                    )
                    cursor.execute(
                        """
                        UPDATE identity_registry.fingerprint
                        SET last_seen_at = GREATEST(last_seen_at, %s)
                        WHERE dataset_code=%s AND source_record_id=%s
                          AND content_sha256=%s
                        """,
                        (observed, dataset, record_id, fingerprint),
                    )
                    cursor.execute(
                        """
                        UPDATE identity_registry.identity
                        SET last_seen_at = GREATEST(last_seen_at, %s)
                        WHERE dataset_code=%s AND source_record_id=%s
                        """,
                        (observed, dataset, record_id),
                    )
                    cursor.execute(
                        """
                        INSERT INTO identity_registry.batch_observation (
                            dataset_code, source_record_id, content_sha256,
                            source_batch_ref, first_seen_at
                        ) VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (
                            dataset_code, source_record_id, content_sha256, source_batch_ref
                        ) DO NOTHING
                        """,
                        (dataset, record_id, fingerprint, batch_ref, observed),
                    )
                    results[item["index"]] = {
                        "dataset": dataset,
                        "record_id": record_id,
                        "content_fingerprint": fingerprint,
                        "batch_ref": batch_ref,
                        "status": status,
                    }
        return results
