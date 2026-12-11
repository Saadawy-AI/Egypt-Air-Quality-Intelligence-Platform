# Cross-Batch Identity Registry — Design and Implementation Status

Date: 2026-12-08

## Objective

Detect three distinct outcomes across Silver micro-batches without rewriting accepted historical facts:

1. Same `record_id` + same `content_fingerprint` in a later batch: duplicate delivery / replay.
2. Same `record_id` + different `content_fingerprint`: content conflict requiring quarantine/review.
3. Same identity and content repeated by a retry of the same batch: idempotent replay.

The registry is keyed by `(dataset, record_id)`; fingerprints are separately keyed by `(dataset, record_id, content_fingerprint)`. Batch observations are keyed by the same triplet plus `batch_ref`.

## Implemented reference backend

Module: `ingestion/utils/cross_batch_identity_registry.py`

The SQLite implementation provides:
- Durable local persistence and explicit schema versioning.
- WAL mode, `synchronous=FULL`, foreign-key enforcement, busy timeout and `BEGIN IMMEDIATE` transactional registration.
- Atomic batch registration: invalid input or identity-contract drift rolls back the entire registration transaction.
- Stable source-code and event-time checks for an existing identity.
- Idempotent replays within the same batch.
- Separate statuses for cross-batch duplicate content and same-/cross-batch content conflicts.
- Read-only summary and conflict inspection.
- No mutation of existing Silver facts; registry observations are independent state.

Status values:
- `NEW_IDENTITY`
- `SAME_BATCH_REPLAY`
- `DUPLICATE_SAME_CONTENT_CROSS_BATCH`
- `CONTENT_CONFLICT_SAME_BATCH`
- `CONTENT_CONFLICT_CROSS_BATCH`

## Deliberate deployment boundary

This is a **local durable reference implementation**, not the production registry service. SQLite is explicitly rejected for URI-backed/in-memory/UNC locations and must not be placed on ADLS, NFS, SMB, or a shared container volume. It is not wired into `spark/silver/ingestion.py`, and no production micro-batch is being rejected or rewritten based on this prototype.

A production deployment needs an owner-approved transactional shared store (most likely a dedicated schema/database in the operational PostgreSQL boundary or an approved equivalent), migration/backup/restore policy, retention, RBAC, HA, concurrency and recovery tests. It also needs a frozen identity contract and an explicit decision for source-level batch ID versus Silver Structured Streaming batch ID. Do not silently equate the two.

## Current data readiness

The active local path `/opt/project-data/silver` currently contains only isolated DWH prototype directories; a read-only scan found **zero non-prototype Silver Parquet files**. Therefore there is no active Silver snapshot from which to backfill the registry or measure historical cross-batch collision rates. The DWH prototype data must not be used as production registry seed data.

The current Silver parser computes `content_fingerprint` for OpenAQ records; the field is null for Open-Meteo records. A cross-source production registry must define and test a canonical content fingerprint for Open-Meteo before enabling registry enforcement for those datasets. No fingerprint is to be fabricated from volatile ingestion metadata.

## Validation

Unit tests: `testing/unit/ingestion/test_cross_batch_identity_registry.py`

Coverage includes persistence/reopen, duplicate delivery across batches, content conflicts in and across batches, dataset scoping, atomic rollback, invalid/naive timestamps, local-path enforcement, stable identity fields, concurrent writers, and UTC normalization.

The module is intentionally a separately testable primitive. Wiring it into the Structured Streaming foreachBatch path is blocked until the shared-store and data-contract decisions above are approved.

## 10. PostgreSQL adapter implementation and runtime status update (2026-12-08)

Added opt-in `ingestion/utils/postgres_identity_registry.py` and disposable-database integration tests in `testing/unit/ingestion/test_postgres_identity_registry.py`. The adapter uses psycopg 3, validates SHA-256 fingerprints, normalizes timezone-aware timestamps to UTC, sorts identity keys before locking, uses `SELECT ... FOR UPDATE`, and treats each `register_batch` call as one atomic transaction. It requires an explicit DSN and an already-created schema; it is not connected to any ingestion job.

A classification-precedence edge case was found and fixed in both SQLite and PostgreSQL: exact replay is determined by the exact identity/fingerprint/batch tuple; if the current batch already contains a different fingerprint for that identity, the new observation is a same-batch conflict even if the incoming fingerprint has appeared in another batch. The SQLite regression test now covers this sequence.

Disposable PostgreSQL 16 runtime verification: **8/8 integration tests passed**, including idempotent replay, cross-batch duplicate, retained conflict, same-batch precedence, atomic rollback on identity drift, concurrent writers, dataset scoping, deterministic lock ordering for opposite multi-identity input order, and SHA-256 validation. The test container `eaqi-identity-registry-test` used no project volume and was stopped; Docker `--rm` removed it. No existing project database/container/volume was modified.

Final focused local validation: Ruff PASS; Python compilation PASS; **26 passed, 8 skipped** (the PostgreSQL integration tests skip when the explicit disposable DSN is absent); Docker Compose config PASS; `git diff --check` PASS with existing LF/CRLF warnings. The 8 skipped tests were separately executed against the disposable PostgreSQL 16 instance and all passed.

The PostgreSQL backend remains an integration candidate only. It is not production-wired, no migration has been applied to the project OLAP/OLTP databases, and Gate 0 / source fingerprint contracts / ownership and security approvals remain blockers.


## 11. Typed Silver-to-registry observation adapter (2026-12-08)

Added `ingestion/utils/registry_observation.py` as a narrow, opt-in adapter from typed Silver rows to the PostgreSQL registry input contract.

Guardrails:
- Only OpenAQ `openaq_measurements` rows are currently eligible.
- Only the versioned `c2-<64 lowercase hex>` fingerprint is accepted; the version prefix is removed because PostgreSQL stores the digest as a bare SHA-256 value.
- Open-Meteo `p2` fingerprints are rejected because model-vintage semantics remain unqualified.
- The source batch reference must be the persisted `sbr1-<uuidhex>` extraction occurrence reference from the source envelope. Spark micro-batch IDs, Airflow run IDs, and synthetic Silver batch references are not substituted.
- Event and observation timestamps must be timezone-aware and are normalized to UTC.
- The adapter is not invoked by `write_batch`, Spark streaming, Airflow, or any production process.

Unit tests cover successful translation, Open-Meteo rejection, provisional fingerprint rejection, missing/invalid source batch references, and naive timestamps.

This closes only a format-compatibility gap between the current OpenAQ c2 output and the PostgreSQL adapter input. It does not establish that OpenAQ identity v1 is provider-approved, prove source-batch-reference stability across every retry path, or authorize registry enforcement.

## 12. Retry-scope verification across OpenAQ and Open-Meteo (2026-12-08)

Inspected the actual Airflow local-ingestion DAG and orchestration path:
- `eaqi_local_ingestion` passes `dag_id:run_id` to `run_ingestion`; Airflow task retries reuse that DAG run reference.
- `run_ingestion` passes the same extraction reference to OpenAQ Latest and Open-Meteo processing.
- OpenAQ Latest derives a distinct occurrence reference per location/request scope; its scope includes latest endpoint, location ID, sensor metadata endpoint, pagination mode and page size.
- Open-Meteo derives a distinct occurrence reference per source/governorate request scope using the source, dataset, endpoint and full request parameters.
- Historical OpenAQ backfill requires an explicit `--extraction-run-ref` to resume the same occurrence after a process restart; absent that option, a new run reference is generated once per CLI invocation. This remains an operator responsibility for offline backfill resumes.

Added regression tests proving:
- Open-Meteo retry reuses the same occurrence reference even when retrieval timestamp changes.
- Provider response-content digest changes when a payload revision is observed within the same extraction occurrence.
- Open-Meteo source and governorate scopes produce distinct occurrence references.
- OpenAQ Latest same Airflow run retry reuses the reference and a subsequent run produces a new reference (existing test).

No provider calls were made; tests use deterministic fixtures. This verifies deterministic reference derivation and orchestration argument propagation, not durable Airflow metadata persistence outside the DAG run record nor end-to-end Kafka replay behavior.

## 13. Registry adapter now verifies the complete typed source envelope (2026-12-08)

The registry observation adapter now requires `source_envelope_json`; a flattened `source_batch_ref` string by itself is not accepted as sufficient provenance.

Before producing a PostgreSQL observation, it:
- Parses and validates the complete versioned envelope using the shared source-envelope validator.
- Confirms source code, dataset and source batch reference exactly match the typed Silver columns.
- Confirms the typed extraction run reference exactly matches the envelope extraction run reference.
- Rejects missing, malformed or mismatched envelopes before any registry call can be made.

This narrows the trust boundary: a syntactically valid but unrelated `sbr1-...` value cannot silently be attached to a different source observation.