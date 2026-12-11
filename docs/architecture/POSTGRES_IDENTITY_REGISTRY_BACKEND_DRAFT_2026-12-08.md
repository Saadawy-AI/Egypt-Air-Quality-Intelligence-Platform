# PostgreSQL Cross-Batch Identity Registry — Backend Draft

**Status: DESIGN ONLY / NOT APPROVED / NOT APPLIED**  
**Target under consideration:** the isolated `egypt_air_warehouse` PostgreSQL 16 database.  
**SQL draft:** `postgres/olap/drafts/20261208_identity_registry_NOT_FOR_APPLY.sql`.

## 1. Why this is separate

The local SQLite registry is a tested reference implementation, not a shared production store. It must not be placed on ADLS, NFS, SMB, or a shared container volume.

The OLTP `processed_gold_batches` table records operational batch processing. The OLAP `core.source_batch_registry` records committed Gold publication batches. Neither has the grain required for source-record identity across ingestion batches. This proposal introduces a separate, reviewable identity registry and does not alter either existing registry.

The SQL is stored outside `postgres/olap/migrations`; the migration runner will not discover it. It has not been executed against any database.

## 2. Proposed relational model

| Relation | Key | Purpose |
|---|---|---|
| `identity_registry.identity` | dataset + source record ID | Immutable source code and canonical UTC event time; first/last seen |
| `identity_registry.fingerprint` | dataset + record ID + SHA-256 | Retains every distinct canonical content version |
| `identity_registry.batch_observation` | dataset + record ID + fingerprint + source batch ref | Idempotent evidence that content was observed in a source batch |

All keys are dataset-scoped. The same provider record identifier in two datasets is not automatically the same identity. Foreign keys use natural composite keys and reject orphan fingerprints/observations. Conflicting fingerprints are retained, not overwritten.

### Batch reference contract

Use a stable source-ingestion batch reference (for example, a provider retrieval batch UUID persisted in Bronze metadata). Do not use a Spark micro-batch ID, Airflow run ID, process UUID, or retry-generated value: those identify execution attempts and would make a replay appear to be a new source batch.

The source-batch reference format, producer, uniqueness scope, and retention must be standardized before implementation. If an upstream source cannot supply a stable reference, the ingestion layer must mint and persist one once at Bronze landing, then reuse it on retries.

## 3. Transaction and concurrency contract

Implement one database transaction per bounded registration unit. For a multi-record batch:
1. Validate the complete input before opening the transaction: dataset, record ID, source code, canonical UTC timestamp, SHA-256 format, and stable batch reference.
2. Sort records by `(dataset_code, source_record_id)` to provide a deterministic lock order and reduce deadlocks.
3. Insert the identity row with `ON CONFLICT DO NOTHING`.
4. Select that identity row `FOR UPDATE`. This serializes concurrent writers for the same dataset/record identity.
5. Compare `source_code` and `canonical_event_time_utc` with the stored values. Any drift is a hard contract violation; abort the transaction. Do not silently mutate the identity.
6. Before inserting, inspect whether the fingerprint exists for this identity and whether the exact fingerprint/batch observation exists. Also inspect whether a different fingerprint has already been observed in this same batch.
7. Insert the fingerprint with `ON CONFLICT DO NOTHING`, then insert the batch observation with `ON CONFLICT DO NOTHING`.
8. Commit the entire bounded unit. Any validation, metadata-drift, or database error rolls back the entire unit.

The identity row lock is the serialization point. All writers must follow the same lock protocol. A unique constraint alone is not a sufficient concurrency design for status classification. For large batches, use bounded chunks and document whether atomicity is per chunk or per full source batch; do not imply full-batch atomicity if chunks commit independently.

## 4. Classification precedence

Classification is computed from the pre-insert state while holding the identity lock:

| Status | Condition |
|---|---|
| `NEW_IDENTITY` | No identity existed before this registration |
| `CONTENT_CONFLICT_SAME_BATCH` | A different fingerprint for this identity already exists in the same source batch |
| `CONTENT_CONFLICT_CROSS_BATCH` | A different fingerprint exists for this identity in another batch, and same-batch conflict does not take precedence |
| `SAME_BATCH_REPLAY` | Exact identity + fingerprint + source batch observation already exists |
| `DUPLICATE_SAME_CONTENT_CROSS_BATCH` | Fingerprint exists, exact batch observation does not, and no conflicting fingerprint exists |

A new fingerprint for an existing identity is a conflict, not a duplicate. Preserve both fingerprints and the batch evidence for investigation. Do not pick a winner or update the original fingerprint.

For a brand-new identity, the first fingerprint/batch observation is registered with `NEW_IDENTITY`. For an existing identity whose first observed fingerprint is new, classify it as a content conflict.

## 5. Source-specific blockers

- OpenAQ has a content fingerprint in the current ingestion lineage, but its canonical field set and normalization still require contract approval.
- Open-Meteo Silver currently has NULL `content_fingerprint`. A canonical, nonvolatile fingerprint specification is required; exclude retrieval timestamps, ingestion timestamps, request IDs, and other volatile metadata.
- Do not seed this registry from the local DWH prototype. The active Silver location was previously checked and contained no non-prototype Silver Parquet data; no defensible historical collision/backfill rate is available.
- Do not register rows from the prototype or fabricate source identity where source IDs are absent.

## 6. Security and operations still to decide

Before implementation, obtain explicit decisions for:
- Schema owner and least-privilege writer/read-only roles; no role names or grants are included in the draft.
- Whether row-level security is required and the dataset-level access boundary.
- Data classification, retention, archival, deletion/correction policy, and audit access.
- PostgreSQL HA, backup/restore RPO/RTO, connection pooling, statement/lock timeouts, monitoring, and capacity.
- Deadlock retry policy (bounded retries only for serialization/deadlock errors; never retry contract violations).
- Transaction sizing and failure recovery for partially landed source batches.
- Whether this registry is OLAP-only or requires a dedicated database/service in a later architecture decision.

## 7. Acceptance tests required before a production migration

1. Fresh schema creation on disposable PostgreSQL 16.
2. Duplicate exact observation is idempotent under concurrent sessions.
3. Same content across different source batches classifies as cross-batch duplicate.
4. Different content in the same batch and across batches is retained and classified correctly.
5. Simultaneous conflicting writes to one identity serialize and never lose a fingerprint.
6. Metadata drift (source code/event time) rolls back the whole registration unit.
7. Failure midway through a bounded unit rolls back all its writes.
8. Concurrent multi-identity batches in opposite input order do not create avoidable deadlocks (adapter must sort lock keys).
9. Connection loss/transaction retry does not duplicate observations.
10. Backup/restore preserves identities, fingerprints, and batch observations.

The tests must run only against disposable databases. A static SQL check is not a substitute for PostgreSQL runtime concurrency tests.

## 8. Explicit non-actions and current disposition

- No database connection was opened.
- No migration was applied; no running container or volume was changed.
- No existing OLTP/OLAP table, schema, role, or grant was changed.
- No data was backfilled.
- No Spark streaming integration was added.
- The existing SQLite reference registry remains the only implemented registry.

**Decision:** retain this as a design draft. Gate 0 remains a hard blocker for production schema publication. Do not mark the identity-registry P0 closed until canonical identity/fingerprint contracts, ownership/security, PostgreSQL runtime acceptance, and approved production integration are complete.

## 9. PostgreSQL adapter and disposable runtime validation (2026-12-08)

Implemented an opt-in adapter in `ingestion/utils/postgres_identity_registry.py`. It requires an explicit PostgreSQL DSN and an already-provisioned `identity_registry` schema; it is not wired into Spark, Airflow, or production ingestion. It validates lowercase 64-character SHA-256 digests, normalizes timezone-aware timestamps to UTC, sorts identity lock keys deterministically, serializes each identity with `SELECT ... FOR UPDATE`, and commits/rolls back the complete registration call as one transaction.

Added `testing/unit/ingestion/test_postgres_identity_registry.py`. Tests are skipped unless `EAQI_IDENTITY_REGISTRY_TEST_DSN` is explicitly set, and they refuse to run unless `current_database()` is exactly `eaqi_identity_registry_test`. The SQL draft remains outside the production migration directory.

### Classification correction

Reviewing the SQLite reference and the PostgreSQL adapter exposed a precedence edge case: a record whose exact fingerprint was already seen in a different batch must still be classified as a same-batch conflict if that current batch already contains a different fingerprint for the same identity. Classification is now:
1. Exact identity + fingerprint + batch observation already exists → `SAME_BATCH_REPLAY`.
2. A different fingerprint for this identity already exists in this batch → `CONTENT_CONFLICT_SAME_BATCH`.
3. Same fingerprint exists, but not in this batch → `DUPLICATE_SAME_CONTENT_CROSS_BATCH`.
4. Existing identity, new fingerprint, no observation for this identity in this batch → `CONTENT_CONFLICT_CROSS_BATCH`.
5. No identity existed before this registration → `NEW_IDENTITY`.

The SQLite implementation was corrected and a regression test was added. The PostgreSQL implementation uses the same precedence. PostgreSQL requires a canonical SHA-256 digest; the SQLite test/reference backend accepts arbitrary non-empty fingerprints for its earlier unit fixtures. Production fingerprint generation still requires a source-specific approved canonicalization contract.

### Disposable PostgreSQL 16 test execution

Created a temporary PostgreSQL 16 container named `eaqi-identity-registry-test`, with no project volume and a loopback-only host port. Applied the NOT-FOR-APPLY draft only to its dedicated database `eaqi_identity_registry_test`. Runtime integration tests passed:
- First-seen identity, exact replay, and same-content cross-batch duplicate.
- Cross-batch content conflict retained as a second fingerprint.
- Same-batch conflict precedence.
- Atomic rollback on source/event-time identity drift.
- Concurrent writers serialize correctly (one new identity, three cross-batch duplicates).
- SHA-256 input validation.
- Dataset-scoped identity.
- Opposite input order for concurrent multi-identity batches (deterministic lock order).

The initial six runtime tests passed (**6/6**); two additional dataset-scope and opposite-order concurrency tests were added afterward and require a final rerun before acceptance. The temporary PostgreSQL container is disposable and must be stopped/removed after final validation.

No production OLTP/OLAP database, existing project container, persistent volume, migration runner, Spark checkpoint, or ingestion workflow was modified. The adapter is a tested integration candidate, not production-wired or approved for deployment.


## 10. Bounded Spark capture primitive (2026-12-08)

Added two opt-in primitives:
- `ingestion/utils/registry_capture.py` validates each complete chunk before the database call, submits bounded chunks to `register_batch`, aggregates classification counts, and propagates every validation/database/result-contract failure.
- `spark/silver/registry_capture.py` filters only OpenAQ `openaq_measurements` rows, requires the Spark SQL session timezone to be exactly UTC, maps Spark `TimestampType` values to explicit UTC datetimes, and invokes PostgreSQL registration from `foreachPartition` using a top-level serializable writer.

### Retry and transaction semantics
- No Spark driver `collect()` or per-record network request is used.
- Each executor partition constructs a registry adapter; each bounded chunk is one PostgreSQL transaction.
- A partition may commit earlier chunks before a later chunk fails. This is intentionally **chunk-atomic, not micro-batch-atomic**.
- Exceptions propagate from `foreachPartition`, failing the Spark task/query path rather than silently skipping capture.
- Spark task retries replay committed identity/fingerprint/batch tuples; the registry key makes these writes idempotent.
- Multiple fingerprints for the same identity and source batch are both retained. The first may classify as first-seen; subsequent variants classify as same-batch conflict. No variant is discarded by this primitive.
- The helper must be called on the pre-conflict/pre-dedup valid OpenAQ DataFrame if later approved; calling it after `mark_same_batch_conflicts` would lose the conflict variants that it is intended to retain.

### Deliberate non-integration
The primitive is **not called** by `spark/silver/ingestion.py::write_batch`, Airflow, or any active streaming query. No feature flag or production DSN was added. This is intentional: Gate 0, source identity/fingerprint approval, database ownership/security, and operational acceptance remain open. Do not wire it into the active query until those gates are signed off.

### Tests
- Pure bounded-capture tests cover chunking, empty partitions, validation-before-write, fail propagation, invalid configuration, and result-count contract.
- Spark timestamp adapter tests cover naive Spark timestamps interpreted under the enforced UTC session and offset-aware timestamp normalization.