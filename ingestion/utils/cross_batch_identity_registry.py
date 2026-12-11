"""Local durable cross-batch identity registry reference implementation.

This SQLite backend is intentionally not wired into the streaming writer.
It is suitable for a single host with a local persistent filesystem only.
Do not place its database on ADLS, NFS, SMB, or a shared container volume.
Production deployment requires an approved transactional shared database.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping
from urllib.parse import urlparse


SCHEMA_VERSION = 1
VALID_STATUSES = {
    "NEW_IDENTITY",
    "SAME_BATCH_REPLAY",
    "DUPLICATE_SAME_CONTENT_CROSS_BATCH",
    "CONTENT_CONFLICT_SAME_BATCH",
    "CONTENT_CONFLICT_CROSS_BATCH",
}


def _utc(value: str | datetime | None) -> str:
    if value is None:
        parsed = datetime.now(timezone.utc)
    elif isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        text = value.strip().replace("Z", "+00:00")
        if not text:
            raise ValueError("observed_at_utc must be non-empty")
        parsed = datetime.fromisoformat(text)
    else:
        raise ValueError("observed_at_utc must be an ISO timestamp or datetime")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("observed_at_utc must include an explicit UTC offset")
    return (
        parsed.astimezone(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def _required_text(record: Mapping, key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value.strip()


class CrossBatchIdentityRegistry:
    """Transactional SQLite index for identity/fingerprint observations."""

    def __init__(self, database_path: str | Path, *, busy_timeout_ms: int = 10_000):
        raw = str(database_path)
        parsed = urlparse(raw)
        is_windows_drive = len(parsed.scheme) == 1 and raw[1:3] in (":\\", ":/")
        if (
            (parsed.scheme and not is_windows_drive)
            or raw == ":memory:"
            or raw.startswith(("\\\\", "//"))
        ):
            raise ValueError(
                "registry requires a local persistent filesystem path; "
                "URI, in-memory and remote filesystems are unsupported"
            )
        self.path = Path(database_path).expanduser().resolve()
        if busy_timeout_ms < 0:
            raise ValueError("busy_timeout_ms cannot be negative")
        self.busy_timeout_ms = int(busy_timeout_ms)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=self.busy_timeout_ms / 1000,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute(f"PRAGMA busy_timeout={self.busy_timeout_ms}")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA_VERSION):
                raise RuntimeError(
                    f"unsupported registry schema version {version}; expected {SCHEMA_VERSION}"
                )
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS identity (
                    dataset TEXT NOT NULL,
                    record_id TEXT NOT NULL,
                    source_code TEXT NOT NULL,
                    event_time_utc TEXT,
                    first_seen_utc TEXT NOT NULL,
                    last_seen_utc TEXT NOT NULL,
                    fingerprint_count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (dataset, record_id)
                );

                CREATE TABLE IF NOT EXISTS fingerprint (
                    dataset TEXT NOT NULL,
                    record_id TEXT NOT NULL,
                    content_fingerprint TEXT NOT NULL,
                    first_seen_utc TEXT NOT NULL,
                    last_seen_utc TEXT NOT NULL,
                    PRIMARY KEY (dataset, record_id, content_fingerprint),
                    FOREIGN KEY (dataset, record_id)
                        REFERENCES identity(dataset, record_id)
                );

                CREATE TABLE IF NOT EXISTS batch_observation (
                    dataset TEXT NOT NULL,
                    record_id TEXT NOT NULL,
                    content_fingerprint TEXT NOT NULL,
                    batch_ref TEXT NOT NULL,
                    first_seen_utc TEXT NOT NULL,
                    last_seen_utc TEXT NOT NULL,
                    observation_count INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY (dataset, record_id, content_fingerprint, batch_ref),
                    FOREIGN KEY (dataset, record_id, content_fingerprint)
                        REFERENCES fingerprint(dataset, record_id, content_fingerprint)
                );

                CREATE INDEX IF NOT EXISTS idx_identity_conflicts
                    ON fingerprint(dataset, record_id);
                CREATE INDEX IF NOT EXISTS idx_batch_observation_batch
                    ON batch_observation(dataset, batch_ref);
                """
            )
            connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def register_batch(self, records: Iterable[Mapping]) -> list[dict]:
        """Register a complete batch atomically; malformed input rolls back all rows.

        Each record requires dataset, record_id, content_fingerprint, batch_ref,
        and source_code. event_time_utc is optional; observed_at_utc defaults to now.
        Replaying the same identity/fingerprint/batch is idempotent.
        """
        prepared = []
        for record in records:
            if not isinstance(record, Mapping):
                raise ValueError("each registry record must be a mapping")
            dataset = _required_text(record, "dataset")
            record_id = _required_text(record, "record_id")
            fingerprint = _required_text(record, "content_fingerprint")
            batch_ref = _required_text(record, "batch_ref")
            source_code = _required_text(record, "source_code")
            event_time = record.get("event_time_utc")
            event_time_utc = None if event_time is None else _utc(event_time)
            observed_at = _utc(record.get("observed_at_utc"))
            prepared.append(
                {
                    "dataset": dataset,
                    "record_id": record_id,
                    "content_fingerprint": fingerprint,
                    "batch_ref": batch_ref,
                    "source_code": source_code,
                    "event_time_utc": event_time_utc,
                    "observed_at_utc": observed_at,
                }
            )

        results = []
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                for item in prepared:
                    dataset = item["dataset"]
                    record_id = item["record_id"]
                    fingerprint = item["content_fingerprint"]
                    batch_ref = item["batch_ref"]
                    observed = item["observed_at_utc"]

                    identity = connection.execute(
                        """
                        SELECT source_code, event_time_utc, fingerprint_count
                        FROM identity WHERE dataset=? AND record_id=?
                        """,
                        (dataset, record_id),
                    ).fetchone()

                    if identity is None:
                        status = "NEW_IDENTITY"
                        connection.execute(
                            """
                            INSERT INTO identity (
                                dataset, record_id, source_code, event_time_utc,
                                first_seen_utc, last_seen_utc, fingerprint_count
                            ) VALUES (?, ?, ?, ?, ?, ?, 1)
                            """,
                            (
                                dataset,
                                record_id,
                                item["source_code"],
                                item["event_time_utc"],
                                observed,
                                observed,
                            ),
                        )
                        connection.execute(
                            """
                            INSERT INTO fingerprint (
                                dataset, record_id, content_fingerprint,
                                first_seen_utc, last_seen_utc
                            ) VALUES (?, ?, ?, ?, ?)
                            """,
                            (dataset, record_id, fingerprint, observed, observed),
                        )
                    else:
                        if (
                            identity["source_code"] != item["source_code"]
                            or identity["event_time_utc"] != item["event_time_utc"]
                        ):
                            raise ValueError(
                                f"identity contract drift for {dataset}/{record_id}: source_code or event_time_utc changed"
                            )
                        same_fingerprint = connection.execute(
                            """
                            SELECT 1 FROM fingerprint
                            WHERE dataset=? AND record_id=? AND content_fingerprint=?
                            """,
                            (dataset, record_id, fingerprint),
                        ).fetchone()
                        same_batch = connection.execute(
                            """
                            SELECT 1 FROM batch_observation
                            WHERE dataset=? AND record_id=? AND batch_ref=?
                            LIMIT 1
                            """,
                            (dataset, record_id, batch_ref),
                        ).fetchone()
                        exact_observation = connection.execute(
                            """
                            SELECT 1 FROM batch_observation
                            WHERE dataset=? AND record_id=? AND batch_ref=?
                              AND content_fingerprint=?
                            """,
                            (dataset, record_id, batch_ref, fingerprint),
                        ).fetchone()
                        if exact_observation:
                            status = "SAME_BATCH_REPLAY"
                        elif same_batch:
                            status = "CONTENT_CONFLICT_SAME_BATCH"
                        elif same_fingerprint:
                            status = "DUPLICATE_SAME_CONTENT_CROSS_BATCH"
                        else:
                            status = "CONTENT_CONFLICT_CROSS_BATCH"

                        if not same_fingerprint:
                            connection.execute(
                                """
                                INSERT INTO fingerprint (
                                    dataset, record_id, content_fingerprint,
                                    first_seen_utc, last_seen_utc
                                ) VALUES (?, ?, ?, ?, ?)
                                """,
                                (dataset, record_id, fingerprint, observed, observed),
                            )
                            connection.execute(
                                """
                                UPDATE identity
                                SET fingerprint_count=fingerprint_count+1,
                                    last_seen_utc=?
                                WHERE dataset=? AND record_id=?
                                """,
                                (observed, dataset, record_id),
                            )
                        else:
                            connection.execute(
                                """
                                UPDATE fingerprint SET last_seen_utc=?
                                WHERE dataset=? AND record_id=? AND content_fingerprint=?
                                """,
                                (observed, dataset, record_id, fingerprint),
                            )
                            connection.execute(
                                """
                                UPDATE identity SET last_seen_utc=?
                                WHERE dataset=? AND record_id=?
                                """,
                                (observed, dataset, record_id),
                            )

                    connection.execute(
                        """
                        INSERT INTO batch_observation (
                            dataset, record_id, content_fingerprint, batch_ref,
                            first_seen_utc, last_seen_utc, observation_count
                        ) VALUES (?, ?, ?, ?, ?, ?, 1)
                        ON CONFLICT(dataset, record_id, content_fingerprint, batch_ref)
                        DO NOTHING
                        """,
                        (
                            dataset,
                            record_id,
                            fingerprint,
                            batch_ref,
                            observed,
                            observed,
                        ),
                    )
                    results.append(
                        {
                            "dataset": dataset,
                            "record_id": record_id,
                            "content_fingerprint": fingerprint,
                            "batch_ref": batch_ref,
                            "status": status,
                        }
                    )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return results

    def summary(self) -> dict:
        with closing(self._connect()) as connection:
            identities = connection.execute("SELECT COUNT(*) FROM identity").fetchone()[
                0
            ]
            fingerprints = connection.execute(
                "SELECT COUNT(*) FROM fingerprint"
            ).fetchone()[0]
            conflicts = connection.execute(
                """
                SELECT COUNT(*) FROM (
                    SELECT dataset, record_id
                    FROM fingerprint
                    GROUP BY dataset, record_id
                    HAVING COUNT(*) > 1
                )
                """
            ).fetchone()[0]
            cross_batch_duplicates = connection.execute(
                """
                SELECT COUNT(*) FROM (
                    SELECT dataset, record_id, content_fingerprint
                    FROM batch_observation
                    GROUP BY dataset, record_id, content_fingerprint
                    HAVING COUNT(DISTINCT batch_ref) > 1
                )
                """
            ).fetchone()[0]
            return {
                "schema_version": SCHEMA_VERSION,
                "identities": identities,
                "fingerprints": fingerprints,
                "conflicting_identities": conflicts,
                "same_content_seen_in_multiple_batches": cross_batch_duplicates,
            }

    def conflicts(self, *, limit: int = 1000) -> list[dict]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT
                    i.dataset, i.record_id, i.source_code, i.event_time_utc,
                    i.fingerprint_count,
                    f.content_fingerprint, f.first_seen_utc, f.last_seen_utc,
                    GROUP_CONCAT(b.batch_ref, '|') AS batch_refs
                FROM identity AS i
                JOIN fingerprint AS f
                  ON f.dataset=i.dataset AND f.record_id=i.record_id
                LEFT JOIN batch_observation AS b
                  ON b.dataset=f.dataset AND b.record_id=f.record_id
                 AND b.content_fingerprint=f.content_fingerprint
                WHERE i.fingerprint_count > 1
                GROUP BY
                    i.dataset, i.record_id, i.source_code, i.event_time_utc,
                    i.fingerprint_count, f.content_fingerprint,
                    f.first_seen_utc, f.last_seen_utc
                ORDER BY i.dataset, i.record_id, f.content_fingerprint
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]
