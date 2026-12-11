# P0 Remediation Execution Status — 2026-12-08

## Executive status

**P0 remediation is partially complete. Multiple code-level defects have been corrected and regression-tested, including filesystem handling, Silver payload-variant loss, and retry-stable source occurrence lineage. The canonical DWH, qualified 168-hour forecast, and Azure private-network deployment remain blocked by explicit architecture/data/security gates. No cloud deployment or production data migration was attempted.**

| P0 item | Execution status | What changed / why not closed |
|---|---|---|
| Spark Silver/Gold ADLS filesystem compatibility | CODE FIX IMPLEMENTED; LIVE ADLS VALIDATION PENDING | Replaced local OS filesystem calls with Hadoop FileSystem-aware operations; added URI-safe path joins and fail-fast cloud-root validation. |
| Source occurrence lineage and payload-variant preservation | PARTIALLY IMPLEMENTED; END-TO-END / REGISTRY INTEGRATION PENDING | Airflow run IDs now generate retry-stable source batch references for OpenAQ/Open-Meteo; Silver no longer deduplicates different payload variants by logical identity alone. Typed lineage projection and validation are now implemented in Silver output while Bronze preserves the full source envelope in raw JSON. Checkpoint rollout plan, cross-batch registry integration and provider identity semantics remain open. |
| Canonical dimensional Silver DWH end-to-end | BLOCKED BY GATE 0 | Existing Gate 0 review explicitly says schema freeze is NO-GO and lists unresolved source semantics, licensing, provenance, source identity, timezone and registry decisions. |
| Seven-day air-quality/weather forecast + production inference | BLOCKED BY FORECAST CONTRACT / MODEL QUALIFICATION | Current trainer is one-hour-ahead; provider vintage/issue metadata and forecast publishing semantics are incomplete. Existing design explicitly forbids increasing provider horizon until provenance and the correct forecast loading path exist. |
| Azure private networking and workload connectivity | BLOCKED BY INFRASTRUCTURE APPROVAL / EXTERNAL NETWORK VALIDATION | Current subscription inventory found no project VNets, private endpoints, private DNS, Event Hubs or Databricks workspace. Corporate/VPN address overlap and egress design still require owner confirmation. |

## 1. Implemented: URI-aware Spark filesystem layer

### Files changed
- `spark/storage.py` — new Hadoop-aware filesystem helper.
- `spark/silver/ingestion.py`
- `spark/gold/aggregation.py`
- `spark/lake_paths.py`
- `testing/unit/spark/test_storage.py` — new tests.
- `testing/unit/spark/test_lake_paths.py` — updated cloud-root validation tests.

### Technical changes
1. Added URI-safe path joining that preserves `abfss://` schemes.
2. Added Hadoop `FileSystem` operations for directory creation, existence checks and atomic text/JSON publication.
3. Silver now uses Hadoop-aware directory creation and checks for Parquet `_SUCCESS` markers through Hadoop FileSystem.
4. Gold now uses Hadoop-aware directory creation, commit-marker checks and durable DLQ publication.
5. Gold's local test compatibility is preserved by allowing the helper to use local filesystem behavior when no SparkSession is supplied.
6. Remote lake deployments now fail fast unless each layer has its own explicit root (`BRONZE_BASE_URI`, `SILVER_BASE_URI`, `GOLD_BASE_URI`, etc.) and `CHECKPOINT_BASE_URI` is separately configured. A generic remote `LAKE_BASE_URI` is no longer silently reused across layers/checkpoints.

### Validation
- Targeted Ruff: PASS.
- Targeted storage/path/Gold tests: **16 passed**.
- Full repository Ruff: PASS.
- Non-Spark test suite: **286 passed, 6 deselected**.
- Docker Compose configuration validation: PASS.
- Azure Bicep compilation: PASS (existing template; no infrastructure deployment).
- Static scan of Silver/Gold confirmed the targeted local filesystem calls were removed.

### Not yet proven
No live ADLS write/read test was run. The subscription inventory shows the existing storage account still has public network access enabled and Shared Key access enabled, while the private endpoint and managed-identity path is not yet deployed. The Hadoop adapter is code-ready for an integration test, but the cloud path must not be called production-validated until ABFS authentication, RBAC, private DNS and read/write permissions are tested from the actual Databricks compute identity.

## 2. Not implemented: canonical dimensional Silver DWH

The repository's own Gate 0 report states:
- `SCHEMA_FREEZE_GO=NO`.
- Gate 0 is not passed.
- The contract and source semantics are not frozen.
- No production Silver DWH Parquet batches or committed manifests are confirmed.

Open blockers include:
- OpenAQ source-label versus authoritative geography conflict policy.
- UM003 physical meaning and unit.
- Source-scoped station/sensor identity and metadata history.
- CAPMAS boundary vintage, attribution and redistribution rights.
- Open-Meteo model/grid/run provenance and native cadence/interpolation semantics.
- Source-specific timezone fallback and DST behavior.
- Canonical batch-ID test vectors.
- Source registry alignment.
- Canonical read-time OpenAQ projection across existing source schema variants.
- Gold and provider-forecast product contracts.

Implementing the dimensional DWH or publishing data before these decisions are approved would risk permanently encoding incorrect units, geography, identity and provenance into the canonical warehouse. Therefore no DWH SQL, production Silver data or manifests were changed.

**Closure condition:** owner-approved Gate 0 exception register, frozen source/dimension/fact contracts, completed canonical readers, quality gates, and a non-destructive versioned ADLS batch test with a committed manifest. Then wire Gold/OLAP consumers to committed manifests and perform reconciliation before cutover.

## 3. Not implemented: seven-day forecast and production inference

The current system does not have enough approved semantics to safely publish a 168-hour forecast:
- PM2.5 training is one-hour-ahead rolling evaluation, not 168-hour model qualification.
- No approved recursive/direct multi-horizon strategy has passed horizon-wise and governorate-wise evaluation.
- Open-Meteo provider issue/vintage identity is not reliably preserved.
- Retrieval time must not be substituted for provider issue time.
- The provider forecast facts and verification workflow are not populated by the current Gold path.
- Weather forecast strategy and period aggregation semantics are not frozen.
- The existing forecast gap document explicitly says not to extend the request horizon until vintage metadata and the correct provider-forecast loading path are implemented.

No synthetic forecast rows, guessed issue timestamps or unsupported production model were created.

**Closure condition:** approve forecast product contracts and provider-vintage semantics; preserve immutable provider snapshots; qualify a PM2.5 multi-horizon model against persistence baselines by horizon and geography; implement weather forecast ingestion/inference; publish only complete 168-hour/21-period runs; and add later-actual verification.

## 4. Not implemented: Azure private network deployment

The read-only subscription inventory found no project VNet, private endpoint, private DNS zone, NSG, route table, NAT Gateway, Azure Firewall, Event Hubs namespace or Databricks workspace. The current ADLS account is public-network-enabled and allows Shared Key access.

The private-network target design still requires:
- confirmation that candidate CIDRs do not overlap corporate VPN/on-premises/peered networks outside the current subscription;
- approved Databricks VNet injection subnet and NSG configuration;
- approved outbound egress model (NAT Gateway or Azure Firewall) and cost;
- Storage Blob + DFS private endpoints and DNS;
- Event Hubs private endpoint and DNS;
- supported Databricks private access / secure cluster connectivity;
- workload identity, Unity Catalog storage/service credentials and least-privilege RBAC;
- tested private connectivity from actual workloads to both isolated PostgreSQL planes.

Disabling public network access before private endpoints and DNS exist would interrupt access. Creating paid Event Hubs, Databricks, NAT/Firewall or PostgreSQL resources without explicit cost approval would be unsafe. Therefore no Azure resources or network settings were changed.

**Closure condition:** approve CIDR, region, egress and monthly cost; implement Bicep modules; run deployment what-if; deploy non-production infrastructure; validate DNS/TLS/identity from workload subnets; only then disable public access.

## 5. Safety and working-tree notes

- Three original files were copied before editing to: `D:\Projects\egypt_air_quality\_p0_remediation_backup_20261208\`.
- No existing user changes were reset, stashed, cleaned or committed.
- No Docker services, databases, volumes, Kafka topics, checkpoints, lake data or Azure resources were modified.
- No `.env` secret values were read.
- Temporary patch scripts created for the edits were deleted after execution.
- The repository already had a large dirty working tree before this remediation. All pre-existing changes were preserved.

## Final decision

The ADLS filesystem API defect is corrected in code and the local regression suite is green. **The project is still not production-ready** because the dimensional DWH, seven-day forecast and Azure private network work are blocked by explicit contract, data-quality, identity, network and cost approvals. These are not safe to “fix” by guessing or by deploying resources prematurely.

## 6. Follow-up execution — direct multi-horizon PM2.5 research evaluator (2026-12-08)

### Implemented
- Added `ml/training/evaluate_pm25_horizons.py`, a research-only evaluator for 1, 6, 12, 24, 48, 72, 120 and 168-hour direct horizons.
- Each sample aligns its target by exact UTC timestamp rather than row offset, so missing hours are not silently bridged.
- Uses the existing lag/rolling feature set, with the persistence baseline set to the last observation available at forecast origin.
- Uses a global chronological cutoff. Training labels must end strictly before the cutoff; test forecast origins must be at or after it, preventing target-window leakage across the split.
- Reports overall and governorate-level MAE/RMSE/R² and whether the candidate beats persistence on both MAE and RMSE.
- Insufficient horizons are explicitly marked `insufficient_data`; no model or metrics are fabricated.
- The tool writes only a research JSON report. It does not save/register/deploy a model, write forecast rows, or alter production tables.

### Validation
- Focused PM2.5 training + new horizon evaluator tests: **10 passed**.
- Ruff on the new evaluator and tests: **PASS**.
- One initial test expectation was corrected to reflect the defined forecast-origin convention; final run passed.
- The empirical experiment was **not run**: the active Spark container's `/opt/project-data/gold/hourly_measurements_v4` path is absent, and its current `/opt/project-data/gold` directory contains no training product. The Silver DWH prototype is not empty: the existing isolated run_20261207_01 contains Parquet dimensions, a fact dataset, quarantine and lineage outputs. Its report records 1,476 Bronze inputs, 1,285 accepted source rows, 191 quarantined rows and 636 hourly fact rows. This is LOCAL_PROTOTYPE_ONLY output, not a committed production Silver batch; it still requires integrity, grain, referential and business-contract validation. The evaluator therefore awaits a valid, approved historical Gold observation dataset.

### P0 status impact
This is an offline qualification tool only. It does **not** close the seven-day forecast P0. The PM2.5 168-hour model remains unqualified, the provider forecast vintage contract remains unresolved, and no weather forecast publisher or production inference path has been added. The existing two-day API request horizon remains unchanged.

No Docker service, database, volume, checkpoint, lake dataset, Azure resource, model artifact, or production forecast table was modified.

## 7. Follow-up execution — fail-closed PM2.5 model artifact contract (2026-12-08)

### Implemented
- Added `ml/inference/model_contract.py` with fail-closed validation for declared feature order, estimator input dimension, fitted feature names (when present), explicit production approval, and a passed evaluation gate.
- Added six unit tests covering valid approval, stale/reordered metadata, estimator dimension mismatch, fitted feature-name mismatch, missing production approval, and failed evaluation gate.
- Updated `ml/inference/README.md` to require this validator before any future inference adapter invokes a candidate.

### Existing artifact audit finding
The checked-in `07_Machine_Learning/Models/pm25/pm25_hgb_v2.joblib` loads as an 18-feature estimator. Its metadata also declares 18 features and includes `series_code`. Current `ml/training/train_pm25.py` defines 17 feature columns and no longer includes `series_code`. Running the new validator against the current artifact therefore fails closed with a feature-contract mismatch. This confirms the serialized artifact is stale/incompatible with the current training contract; it must not be used for inference. Metadata also states `production_deployed=false` and `candidate_status=not_qualified_baseline_gate_failed`.

No artifact was overwritten, deleted, retrained, or deployed. No inference endpoint was enabled.

### Validation
- Model-contract + horizon evaluator + existing PM2.5 training tests: **16 passed**.
- Ruff on the new/changed Python files: **PASS**.
- Actual artifact validation: **EXPECTED REJECTION** due to current 18-vs-17 feature-contract drift. This is a safety finding, not a test-suite failure.

### Final repository validation after artifact-contract guard
- Repository-wide Ruff: **PASS**.
- Full non-Spark unit suite: **305 passed, 6 deselected**.
- `git diff --check`: **PASS** (only existing LF/CRLF normalization warnings).
- The six newly added artifact-contract tests are included in the full-suite count.

## 8. Follow-up execution — source identity and manifest integrity hardening (2026-12-08)

### Defects found and fixed
- `ingestion/utils/source_batch.py` previously hard-coded `provider="OpenAQ"` for every source. This mislabeled both Open-Meteo Air Quality and Open-Meteo Weather batches in lineage metadata.
- Source-batch metadata now resolves provider name, source type and canonical dataset from the immutable source registry. Unknown/inactive sources, dataset mismatches, unsupported retrieval modes and naive retrieval timestamps fail closed.
- `ingestion/utils/dwh_publication.py` previously accepted a manifest with a non-empty file list without checking that the referenced files existed or matched declared size and SHA-256.
- Manifest publication now rejects unsafe/traversal paths, duplicate file paths, malformed checksums, non-positive file sizes, missing/invalid row counts and any non-PASS quality gate. Before writing the manifest or renaming the staging directory, it verifies each listed file exists inside the staging root and matches the exact byte size and SHA-256.
- The manifest is still written last; an integrity failure leaves the staging batch unpublished.

### Regression coverage
- Added source-registry tests for all three active source codes and provider/source-type/dataset mapping.
- Added rejection tests for unknown source, dataset mismatch, non-passing quality gate and path traversal.
- Added file integrity tests for successful commit and corrupted-size rejection.
- Targeted tests: **13 passed**.
- Ruff on changed files: **PASS**.
- Final full non-Spark suite: **305 passed, 6 deselected, 1 non-fatal joblib CPU-detection warning**. Repository-wide Ruff: **PASS**. Git diff check: **PASS** (line-ending conversion warnings only).

### DWH prototype data inventory correction
A previous note in this report incorrectly stated that the Silver DWH prototype directory contained no Parquet files. Read-only inspection of the mounted Docker lake confirmed that `/opt/project-data/silver/dwh_prototype/run_20261207_01` contains dimension Parquet datasets, the hourly fact dataset, quarantine Parquet and source-batch lineage Parquet. Its quality report records 1,476 Bronze inputs, 1,285 accepted source rows, 191 quarantined rows and 636 hourly fact rows. It is explicitly marked `LOCAL_PROTOTYPE_ONLY`, with no committed manifest. This corrects the inventory statement; it does not authorize production publication.

At the time of this earlier follow-up, the prototype had not yet passed a separate automated reconciliation run. That gap was subsequently closed for the rebuilt run_20261208_02 by the 22-check Spark reconciliation documented in Section 9. File-level manifest integrity and production publication remain unverified because the prototype intentionally has no committed manifest.

### Safety
- Backups for the three changed files were created under `D:\\Projects\\egypt_air_quality\\_p0_followup_backup_20261208\\`.
- No production database, lake dataset, Kafka checkpoint/topic, Docker service or Azure resource was modified.
- The existing prototype was inspected read-only and was not overwritten.

## 9. DWH prototype reconciliation and semantic corrections (2026-12-08)

### Defects discovered in the previous prototype
- `dim_date` included both UTC `calendar_date` and an hour-dependent Cairo local date. That made the same UTC `date_key` appear more than once. The date dimension now contains only the UTC calendar date; Cairo-local date must be derived from the UTC event timestamp under the approved timezone rule.
- The fact contained `sensor_key`, but the prototype did not materialize `dim_sensor`. Added a source/location-scoped sensor dimension with external sensor ID, sensor name, parameter name/unit and canonical metric/unit attributes. It is included in the prototype report and output.
- Point-in-polygon assignment now checks precomputed feature bounding boxes before running exact polygon containment. This preserves exact geometry semantics while avoiding unnecessary polygon traversals.

### Rebuilt isolated prototype
- Output: `/opt/project-data/silver/dwh_prototype/run_20261208_02`
- Input Bronze rows: **1,476**
- Accepted source rows: **1,285**
- Quarantined rows: **191**
- Hourly fact rows: **636**
- Dimensions: 1 source, 4 metrics, 2 governorates, 21 UTC dates, 24 times, 3 locations, 6 sensors.
- Quarantine: all 191 rows are `unmapped_metric_quarantined`; UM003 semantics remain unresolved and were not force-mapped.
- Location metadata: 2 locations remain incomplete; source-label conflicts and coordinate variants are both 0 in this sample.

### Read-only reconciliation
Added `scripts/validate_dwh_prototype.py` and ran it with Spark 3.5.7 against the rebuilt prototype. **22/22 checks passed**:
- report counts match actual fact and quarantine Parquet counts;
- input = accepted + quarantined;
- fact `sample_count` sum = accepted source rows;
- fact grain is unique, keys are non-null, sample counts positive, and values finite;
- all seven dimension primary keys are unique/non-null;
- all seven fact foreign keys resolve to their corresponding dimensions.

This is a material improvement in prototype integrity, but it remains `LOCAL_PROTOTYPE_ONLY`. No committed manifest was written and no production Silver/Gold path was changed. Gate 0 remains NO because the outstanding source, licensing, timezone, metadata, identity and Azure decisions are not approved.

## 10. Final local validation after this follow-up

- Repository-wide Ruff: **PASS**.
- Python compilation for the updated DWH builder and prototype audit: **PASS**.
- Full non-Spark unit suite: **305 passed, 6 deselected, 1 non-fatal joblib CPU-detection warning**.
- Docker Compose configuration validation: **PASS**.
- `git diff --check`: **PASS**; only line-ending conversion warnings were emitted.
- Existing working-tree changes and deletions were preserved; no reset, clean, stash, commit or broad reformat was performed.
- The new prototype path is isolated under `silver/dwh_prototype/run_20261208_02`; production Silver/Gold datasets and checkpoints were not overwritten.


## 11. DWH prototype referential-integrity and UTC-key audit expansion (2026-12-08)

Expanded `scripts/validate_dwh_prototype.py` from 22 to 32 read-only checks. In addition to the existing row reconciliation, dimension-key uniqueness and fact foreign-key checks, the audit now verifies:
- Location source and governorate foreign keys resolve.
- Sensor source and location foreign keys resolve.
- Sensor source identity agrees with its parent monitoring location.
- Fact governorate/source attributes agree with its referenced monitoring location.
- Fact `date_key` and `time_key` are derived from the UTC event instant.
- `dim_date.date_key` matches its UTC calendar date and `dim_time.time_key` matches its hour/minute/second attributes.

The expanded audit was executed with Spark 3.5.7 against the existing isolated `run_20261208_02` prototype. **32/32 checks passed**. Counts remain unchanged: 1,476 input, 1,285 accepted, 191 quarantined, 636 hourly fact rows; all 191 quarantined records remain unmapped UM003. All fact and dimension foreign-key orphan counts are zero.

This was read-only against the prototype data. No production data, manifests, checkpoints, databases, Azure resources or schemas were modified. The prototype remains `LOCAL_PROTOTYPE_ONLY`; Gate 0 remains `SCHEMA_FREEZE_GO=NO`.


### Validation after audit expansion
- Repository-wide Ruff: **PASS**.
- Python compilation of the expanded audit: **PASS**.
- Windows Conda non-Spark suite: **289 passed, 6 deselected, 1 non-fatal joblib CPU-detection warning**. The Spark-marked identity test module was excluded from this local Windows run because its import path resolves `spark.silver` incorrectly in that runner; Spark validation of the prototype itself completed separately in the Spark 3.5.7 container.
- Docker Compose configuration validation: **PASS**.
- `git diff --check`: **PASS**; Git emitted only existing LF/CRLF normalization warnings.
- Temporary schema-inspection script was removed. No Git reset, stash, commit or cleanup was performed.


## 12. Cross-batch identity registry reference implementation (2026-12-08)

Added `ingestion/utils/cross_batch_identity_registry.py`, a durable local SQLite reference backend, and `testing/unit/ingestion/test_cross_batch_identity_registry.py`.

The registry separates identity, content fingerprints, and batch observations. It uses a dataset-scoped identity key, stores multiple fingerprints rather than overwriting earlier content, and reports distinct outcomes for same-batch retries, same-content cross-batch duplicates, and same-/cross-batch content conflicts. Registration is transactional (`BEGIN IMMEDIATE`), WAL-backed with `synchronous=FULL`, foreign-key enforced, busy-timeout configured, and atomic on invalid input or identity-contract drift. Replaying the same record/fingerprint/batch is idempotent. Source code and canonical event time must remain stable for a given identity.

The backend deliberately rejects remote URI, in-memory and UNC paths. It is **not** connected to Spark Structured Streaming and is not a production shared registry. SQLite is only appropriate as a single-host local durable reference; it must not be placed on ADLS/NFS/SMB/shared container storage. Production integration requires approval of a shared transactional database, RBAC, HA, backup/restore, retention, and a decision on source-batch ID versus Silver micro-batch reference. Open-Meteo also needs a canonical non-null content fingerprint before registry enforcement; current Silver records populate `content_fingerprint` only for OpenAQ.

Read-only data readiness check in the Spark master container: active `/opt/project-data/silver` contains only the isolated DWH prototype directories; **zero non-prototype Silver Parquet files** were present. Therefore no historical registry backfill or real cross-batch collision-rate claim is possible yet. Prototype rows were not seeded into the registry.

Validation: 12 new focused registry tests passed, including persistence/reopen, duplicate and conflict detection, atomic rollback, identity drift, concurrency, UTC normalization and local-path enforcement. Repository-wide Ruff passed; Python compilation passed; complete non-Spark unit suite excluding the incompatible Spark-job import module: **301 passed, 1 non-fatal joblib CPU-detection warning**. No production Silver/Gold data, checkpoints, databases, Kafka topics, Azure resources or Git history were changed.

Design and deployment boundary: `docs/architecture/CROSS_BATCH_IDENTITY_REGISTRY_DESIGN_2026-12-08.md`.


## 13. PostgreSQL shared-registry backend design draft (2026-12-08)

Inspected the existing PostgreSQL topology and repository conventions before designing a shared backend. The project has separate OLTP (`egypt_air_operations`) and OLAP (`egypt_air_warehouse`) databases; the OLTP migration runner is explicitly database-guarded, while the OLAP README assigns committed Gold batch lineage to `core.source_batch_registry`. The cross-batch identity registry has a different record-level grain and must not be conflated with either operational batch state or committed Gold publication lineage.

Created:
- `postgres/olap/drafts/20261208_identity_registry_NOT_FOR_APPLY.sql`
- `docs/architecture/POSTGRES_IDENTITY_REGISTRY_BACKEND_DRAFT_2026-12-08.md`

The isolated DDL draft proposes three relations: dataset-scoped stable identity, all observed SHA-256 fingerprints per identity, and idempotent fingerprint observations per stable source-ingestion batch reference. It uses composite primary/foreign keys and retains conflicting fingerprints instead of overwriting them. The design defines a transaction contract using deterministic lock ordering and `SELECT ... FOR UPDATE` on the identity row, immutable source/event-time checks, and explicit classification precedence.

The batch reference is specified as a stable source-ingestion batch identity persisted at Bronze landing, not a Spark micro-batch ID or Airflow run ID. This avoids classifying execution retries as new source batches. Open-Meteo remains blocked until a canonical nonvolatile fingerprint contract is defined.

**Safety boundary:** the SQL is outside `postgres/olap/migrations` and is not discovered by the migration runner. It was not executed. No database connection, container, volume, role, grant, schema, table, or existing data was changed. No backfill or Spark integration was performed. Gate 0 still blocks publication of production DWH schema changes.

Validation performed:
- Draft structural assertions (three tables, composite relationships, SHA-256 check, no role/grant creation, no backfill): **PASS**.
- Ruff on the SQLite registry implementation and its tests: **PASS**.
- Python compilation of the registry module: **PASS**.
- Focused identity-registry and source-lineage tests: **25 passed**.
- `docker compose config -q`: **PASS**.
- `git diff --check`: **PASS**, with existing LF/CRLF normalization warnings only.

The PostgreSQL design is a review artifact, not a production implementation. Required before application: Gate 0 approval, canonical identity/fingerprint semantics, schema/security ownership, retention and recovery decisions, disposable PostgreSQL 16 concurrency/rollback tests, and explicit migration authorization.

## 14. PostgreSQL identity registry adapter and runtime tests (2026-12-08)

Added the opt-in PostgreSQL adapter `ingestion/utils/postgres_identity_registry.py` and integration tests `testing/unit/ingestion/test_postgres_identity_registry.py`. The adapter uses psycopg 3, validates lowercase SHA-256 digests, normalizes timezone-aware timestamps to UTC, sorts dataset/record identity keys before locking, uses `SELECT ... FOR UPDATE` as the per-identity serialization point, and executes each registration call in one database transaction. It requires an explicit DSN and an already-created `identity_registry` schema; it is not wired into Spark, Airflow, or production ingestion.

A classification precedence edge case was found and fixed in both SQLite and PostgreSQL. Exact replay now requires the exact identity/fingerprint/batch tuple. If a different fingerprint for the identity already exists in the current batch, the incoming record is classified as `CONTENT_CONFLICT_SAME_BATCH` even when that fingerprint was previously seen in another batch. Added a regression test for this sequence.

The NOT-FOR-APPLY DDL was executed only in a newly created disposable PostgreSQL 16 container/database (`eaqi-identity-registry-test` / `eaqi_identity_registry_test`), with no project volume and a loopback-only mapped port. **8/8 PostgreSQL integration tests passed**, covering replay/duplicate, retained conflicts, same-batch precedence, rollback on identity drift, concurrent writers, dataset scoping, deterministic lock ordering with opposite input order, and SHA-256 validation. The temporary container was stopped; its `--rm` policy removed it.

Final focused validation: Ruff **PASS**; Python compilation **PASS**; **26 passed, 8 skipped** in the local suite (the 8 PostgreSQL tests skip without an explicit disposable DSN; all 8 were separately executed and passed against PostgreSQL 16); Docker Compose configuration **PASS**; `git diff --check` **PASS** with existing LF/CRLF normalization warnings.

No existing OLTP/OLAP database, project container, persistent volume, production migration, Kafka topic, Spark checkpoint, or ingestion workflow was changed. The adapter remains an unintegrated candidate. Gate 0, canonical source identity/fingerprint contracts, Open-Meteo fingerprint definition, schema ownership, RBAC, retention, HA and recovery approval remain blockers. Do not close the production P0 on the basis of these tests alone.

## 15. Source identity/fingerprint audit and source-envelope contract follow-up (2026-12-08)

Completed a code-level trace of OpenAQ and Open-Meteo extraction, normalization, Kafka publishing, Bronze persistence and Silver identity/deduplication. Findings and decisions are recorded in `docs/architecture/SOURCE_IDENTITY_FINGERPRINT_CONTRACT_AUDIT_2026-12-08.md`.

### Confirmed blockers
- The existing `sb1` `source_batch_id` is deterministic over request scope and response content and excludes retrieval occurrence time. Independent identical retrievals therefore receive the same ID; it is a response snapshot ID, not a source extraction occurrence ID.
- Open-Meteo Silver records have null `content_fingerprint`; the current event key does not distinguish provider corrections/revisions.
- Source batch lineage is not a typed first-class field in Bronze. OpenAQ embeds metadata in the JSON; Open-Meteo has no matching source batch metadata. Spark `foreachBatch` IDs are processing IDs, not source batch IDs.
- Silver stateful `dropDuplicatesWithinWatermark(["record_id"])` executes before the same-batch conflict detector, so distinct variants can be discarded before conflict capture.
- OpenAQ identity v1 assumes globally unique sensor IDs and excludes some period semantics; those assumptions require provider-contract confirmation.

### Safe code changes
- Added `ingestion/utils/source_envelope.py`, a versioned v1 envelope builder/validator. It requires a caller-supplied retry-stable `source_batch_ref` and extraction-run reference; it deliberately does not mint occurrence IDs without a durable extraction-boundary persistence mechanism. Response-content SHA-256 is kept separate.
- Clarified `ingestion/utils/source_batch.py`: it now emits `source_batch_snapshot_id` and `source_batch_semantics=response_content_snapshot`. The old `source_batch_id` remains only as a deprecated compatibility alias. It must not be passed as the registry's `batch_ref`.
- Added 9 source-envelope tests and a regression test demonstrating the response-snapshot/occurrence distinction.
- Added minimal `spark/__init__.py` and `spark/silver/__init__.py` after the full-suite collection exposed a name collision with a third-party site-packages `spark` module. The project import `spark.silver.ingestion` now resolves correctly.

### Validation
- Full non-Spark test suite (default configured testpaths): **330 passed, 8 skipped, 7 deselected**, 1 non-fatal joblib CPU-detection warning.
- Full ingestion unit suite: **223 passed, 8 skipped**.
- Focused source-envelope/source-batch/SQLite registry suite: **38 passed**.
- Ruff on changed Python modules/tests: **PASS**.
- Python compileall for ingestion, spark and unit tests: **PASS**.
- Docker Compose configuration: **PASS**.
- `git diff --check`: **PASS**, with pre-existing line-ending conversion warnings.
- Seven Spark-marked tests are deselected from the Windows suite by design. A direct native Windows Spark UDF test was attempted but the Python worker process crashed; this is an environment limitation and is not reported as a pass. The Docker Spark master/worker images do not include pytest/PySpark as a Python importable test environment and the project tests are not mounted there, so that test still needs execution in the dedicated Spark test image/runtime.

### P0 disposition
These changes harden the contract primitives and prevent future misuse of the response snapshot ID, but do **not** close the source-lineage P0. No clients/producers/Bronze/Silver schemas were rewired, no registry was connected, and no production records were migrated. Durable source occurrence persistence, OpenAQ identity semantics, Open-Meteo spatial/model/variable fingerprint semantics, and pre-dedup conflict capture still require design and approval. Gate 0 remains NO-GO.

No Docker service, database, volume, Kafka topic, checkpoint, lake dataset, model artifact, Azure resource or Git history was changed. Existing dirty working-tree changes/deletions were preserved.

### Dedicated Docker Spark test runner — completed

The repository already contains the intended isolated runner in `docker-compose.spark-test.yml`. The first attempt to execute it used a mistyped working directory and did not run. The corrected command was then executed successfully:

`docker compose -f docker-compose.spark-test.yml run --rm spark-tests`

Result: **7 passed in 18.66s, exit code 0**. This validates the Spark-marked test set in the supported Spark 3.5.7/PySpark Docker test image, including the invalid-identity/quarantine test that cannot run reliably under native Windows Anaconda. The temporary test container was run with the Compose `--rm` policy; the long-running platform services were not recreated or restarted.

This supersedes the earlier statement that the Spark-marked tests were still awaiting execution in the dedicated test image. The Windows Spark test attempt remains a known environment limitation, but the supported Docker runner is now green.


## 11. Follow-up execution — preserve Silver payload variants before deduplication (2026-12-08)

### P0 defect corrected
The Silver stream previously applied `dropDuplicatesWithinWatermark(["record_id"])` before `foreachBatch`. Because record identity intentionally excludes content, this could discard a corrected OpenAQ/Open-Meteo payload before the same-batch conflict detector saw it. Open-Meteo also had a null `content_fingerprint`, so distinct payload variants could not be reliably counted as conflicts.

Changes:
- Silver streaming deduplication now uses a payload-aware composite string in the existing `record_id` state-key column, then restores the original logical `record_id` immediately after the watermark operator. This preserves the state key's column name/type while allowing different payload variants for the same logical record to pass; exact identity+payload replays remain deduplicated within the watermark.
- Added a provisional Open-Meteo payload-variant fingerprint over sorted hourly values, hourly units, requested domain/coordinates, provider model (when exposed), and returned grid coordinates.
- The Open-Meteo fingerprint is explicitly documented in code as **conflict-detection-only**, not an approved source fingerprint or provider-vintage identity. It must not be used to claim model-run lineage or wire the cross-batch registry.
- Added regression tests proving OpenAQ and Open-Meteo records can retain the same logical identity while distinct payloads receive distinct fingerprints.

### Validation
- Isolated Spark 3.5.7 Docker runner: **10 passed in 20.93s**.
- Ruff on changed modules/tests: PASS.
- Python compileall on changed modules/tests: PASS.
- No existing Spark services were restarted; the test container was removed with `--rm`.

### Remaining limitation
This closes the pre-conflict lossy-deduplication defect for variants that enter the same watermark state and makes Open-Meteo variants distinguishable. It does **not** close cross-micro-batch conflict governance or durable source-batch lineage: those still require the approved extraction occurrence reference, provider-semantic decisions, and a production shared registry. The current SQLite/PostgreSQL registry adapters remain unconnected. No production data was rewritten and no checkpoint was reset; existing checkpoint state may need a separately planned migration/rebuild before any production rollout of changed dedupe keys.

No DWH schema, Gold output, forecast artifact, database, Kafka topic, checkpoint, or Azure resource was changed by this follow-up.


## 12. Provider contract evidence update — OpenAQ periods and CAMS forecast horizon (2026-12-08)

Official provider documentation review refined two P0 data-semantic blockers:
- OpenAQ documents that sensor IDs are unique and sensors belong to locations, but does not explicitly provide the cross-location/re-parenting guarantee needed to close our global identity assumption. It also defines timestamps as exclusive time-ending; 03:00 hourly means 02:00–02:59, and distinguishes raw `/measurements` from hourly-mean `/hours`. The current `m1` identity omits period end/interval and endpoint aggregation semantics. Keep it provisional; a versioned identity migration is required before changing IDs.
- Open-Meteo Air Quality docs list CAMS Global as 3-hourly, five-day forecast, updated every 12 hours. The API's generic seven-day parameter limit does not establish seven-day CAMS Global availability. Model-update metadata describes native temporal resolution and model initialization/availability fields where exposed, but the currently captured Air Quality response does not provide a stable model/run identifier. The Single Runs API documentation reviewed does not establish CAMS Global run-vintage support for this endpoint.

Sources reviewed: OpenAQ Sensors, Measurements, Dates/Times and Latest resources; Open-Meteo Air Quality API, Model Updates and Single Runs API. This evidence does not close source identity or forecast qualification. It confirms that a seven-day CAMS Global provider forecast must not be claimed from the current endpoint. The independent ML 168-hour evaluator remains unqualified due to missing approved historical Gold data.

No production API behavior, DWH schema, model, or data was changed in this documentation pass.


## 13. Follow-up execution — retry-stable extraction occurrence lineage (2026-12-08)

### Implemented
- Added `derive_source_batch_ref()` to `ingestion/utils/source_envelope.py`. It derives an occurrence reference from the durable orchestration run reference + source + dataset + endpoint + request scope. Response content and retrieval timestamp are deliberately excluded, so a retry of the same extraction request reuses the same occurrence ref even if the provider response changes; a new Airflow run or request scope gets a different ref.
- The Airflow ingestion DAG now passes `<dag_id>:<run_id>` into `run_ingestion()`. Airflow keeps the same run ID across task retries. Standalone/manual invocation generates a new UUID unless the caller explicitly supplies a stable reference.
- OpenAQ latest ingestion now attaches a validated v1 source envelope per location response, including occurrence ref, extraction run ref, retrieval timestamp, request scope, retrieval mode and canonical response SHA-256.
- Open-Meteo Air Quality and Weather clients now retain the endpoint, exact request parameters and retrieval timestamp. The normalizer/pipeline attaches a corresponding v1 source envelope per source/governorate response.
- The envelope is serialized into the existing string-valued record metadata as `source_envelope_json` plus flattened lineage fields. This is backward-compatible with the current record JSON and Kafka payload shape; Bronze's `raw_value` retains it and Silver's existing metadata map can read it. It is **not yet a typed Bronze schema projection**.

### Validation
- Source-envelope, OpenAQ pipeline, Open-Meteo pipeline/client, ingestion orchestration and Airflow contract tests: **50 passed**.
- Full ingestion + Airflow unit suites: **242 passed, 8 skipped** (the eight PostgreSQL integration tests skip without the isolated test DSN; they were separately run against disposable PostgreSQL 16 in the earlier registry validation).
- Ruff on changed files: PASS.
- Python compileall on ingestion, DAGs and ingestion tests: PASS.

### Remaining limitation
This closes the missing retry-stable extraction occurrence reference at the API-to-Kafka record boundary for the Airflow DAG. It does not yet project envelope fields into typed Bronze columns, integrate the shared identity registry, or prove end-to-end persistence against a running Airflow/Kafka/Bronze/Silver deployment. Cross-batch conflict policy, OpenAQ event identity semantics and Open-Meteo forecast vintage remain open. Do not use the envelope as approval to freeze the DWH schema.

No active service was restarted, no Kafka topic/checkpoint/lake data was rewritten, and no database or Azure resource was modified.


## 14. Consolidated regression verification after source-lineage wiring (2026-12-08)

- Full non-Spark suite: **333 passed, 8 skipped, 10 deselected**, one non-fatal joblib CPU-detection warning.
- Dedicated Spark 3.5.7 Docker runner after payload-aware dedupe changes: **10 passed in 20.93s**.
- Ingestion + Airflow targeted suite: **242 passed, 8 skipped**.
- Repository-wide Ruff: PASS.
- Python compileall for ingestion, Airflow DAGs and ingestion tests: PASS.
- Docker Compose configuration: PASS.
- `git diff --check`: PASS; Git emitted existing LF/CRLF normalization warnings only.
- PostgreSQL registry integration suite: eight tests previously passed against the isolated disposable PostgreSQL 16 test database; they are skipped in the default local suite when the dedicated test DSN is absent.

This verifies local code and isolated Spark behavior. It is not a live Airflow→Kafka→Bronze→Silver soak test, an ADLS integration test, a checkpoint migration test, a production DWH publication, a 168-hour model qualification, or an Azure private-network deployment.


## 15. Additional P0 evidence — UM003 physical unit and Azure Databricks network gap (2026-12-08)

- Official OpenAQ documentation shows parameter ID 125 / `um003` with unit `particles/cm³`. This confirms particle-count concentration, not PM mass concentration. The prototype's quarantine/no-PM1-or-PM2.5-mapping policy is correct. The precise channel-size semantics still need the exact parameter resource description or provider confirmation, so D2 remains partially resolved rather than approved for conformed analytics.
- Static Bicep review confirms the Databricks workspace is not VNet-injected: the resource has no customer VNet or dedicated host/container subnet configuration. The platform VNet is currently conditional on Container Apps and is not the Databricks workspace network. No Storage/DFS or Event Hubs private endpoints/private DNS are declared. Microsoft guidance requires dedicated Databricks host/container subnets (/26 or larger) and explicit egress for new VNets after 2026-03-31. Therefore the existing Bicep is not a deployable private-network solution even though it compiles.
- No Bicep edits or Azure deployments were made because CIDR overlap, VNet topology, egress, region/SKU/cost and security policy remain unapproved.

Official sources: OpenAQ Parameters/Countries; Microsoft Learn Databricks VNet injection and Private Link; Microsoft Learn Event Hubs Private Link.


## 16. Typed Silver source-lineage projection and fail-closed validation (2026-12-08)

### Implementation
- Silver now parses the versioned `source_envelope_json` carried inside the existing Bronze raw JSON metadata map.
- It projects these fields as typed Silver columns: `source_batch_ref`, `extraction_run_ref`, `source_envelope_version`, `retrieved_at_utc` (Spark TimestampType in UTC), `response_content_sha256`, `retrieval_mode`, and the full canonical `source_envelope_json`.
- The parser validates envelope version, source code, source-to-dataset mapping, source type against the canonical source registry, retry-stable reference shape, extraction-run reference, timezone-aware retrieval timestamp, retrieval mode, endpoint, SHA-256 syntax, and equality between the envelope and the flattened metadata fields.
- Legacy records with no envelope remain readable with null lineage columns. If any flattened envelope fields exist without the JSON envelope, or the JSON/flattened metadata disagree, the record is invalid and is routed to the existing quarantine path. This prevents partial lineage from being silently treated as complete.
- Gold's current legacy reader uses an explicit Silver schema and continues to ignore the additional nullable lineage columns; no Gold/DWH schema was frozen or changed. Preserving batch lineage through Gold aggregation remains a separate product-contract task.

### Validation
- Dedicated Spark 3.5.7 Docker suite: **13 passed in 28.13s**.
- Added Spark cases for typed lineage projection, inconsistent envelope/flattened metadata quarantine, and partial envelope quarantine.
- Ruff and compileall: PASS for changed Spark module and tests.

### Scope and remaining limitations
This is typed lineage at the Silver source-curation layer, not a typed Bronze Parquet schema migration. Existing Bronze raw JSON remains the durable envelope carrier. The shared cross-batch registry is not yet called from the streaming job, and Spark checkpoint compatibility/rollout has not been validated against the active production checkpoint. Do not restart Silver with the changed output schema until a checkpoint-safe, isolated integration rollout is approved and verified.


## 17. 168-hour research evaluation using archived OpenAQ JSONL (2026-12-08)

A local-only research dataset was derived from `data/staging/openaq_pm25_historical.jsonl`: 18,220 candidate labelled PM2.5 rows, 18,217 retained hourly aggregates, 1,811 rows with unknown source governorate excluded, zero conflicting identities in the accepted sample, and one evaluated governorate (Cairo). Eligible event-time range: 2022-06-20 through 2025-03-04 UTC. The 2026 unknown-governorate series was not polygon-assigned. Missing hours were not interpolated.

The direct multi-horizon evaluator now ran successfully for all horizons 1/6/12/24/48/72/120/168h. At 168h: 2,441 test rows; MAE 29.62 µg/m³; RMSE 40.91 µg/m³; R² -0.140; persistence MAE 35.22 and RMSE 51.68. The model beats persistence MAE/RMSE but has negative R², is based on only Cairo and stale data ending March 2025, and has no weather/model-run covariates or multi-fold seasonal robustness. **168-hour candidate remains NOT QUALIFIED; no model or forecast was deployed or published.**

Artifacts: `scripts/build_pm25_historical_research_input.py`, its 3 passing unit tests, local-only Parquet/profile under `data/staging/research/pm25_horizon_input_20261208/`, evaluation JSON under `diagnostics/`, and full report `docs/reports/PM25_168H_RESEARCH_2026-12-08.md`.

No production data, Gold dataset, model artifact, database, checkpoint or cloud resource was modified.


## 18. Final regression run after typed source endpoint/type/dataset projection (2026-12-08)

- Full non-Spark suite: **336 passed, 8 skipped, 13 deselected**. The 8 skipped tests are the PostgreSQL integration tests when the dedicated isolated test DSN is not set; those 8 were previously executed successfully against disposable PostgreSQL 16.
- Dedicated Spark 3.5.7 Docker runner: **13 passed in 26.33s**.
- Repository-wide Ruff: PASS (rerun before this last small Spark projection extension; targeted Ruff after it: PASS).
- Python compileall: PASS (rerun before this last small Spark projection extension; changed Spark files compiled as part of the targeted validation).
- Docker Compose config: PASS.
- `git diff --check`: PASS with existing LF/CRLF normalization warnings only.

The typed Silver lineage projection now also exposes source dataset, source type and source endpoint in addition to source batch/run references, envelope version, UTC retrieval time, response digest, retrieval mode and full envelope JSON. The Silver test asserts these typed values. No active streaming query was restarted.


## 19. OpenAQ source-response provenance completeness (2026-12-08)

### Finding and remediation
The OpenAQ normalized measurement is dependent on three provider response components: location metadata (coordinates/labels), the location's sensor catalogue (parameter/unit definitions), and latest measurement values. The previous source-envelope digest covered only the latest-measurement payload, and its request scope omitted the sensor catalogue endpoint and pagination contract.

Updated `ingestion/openaq/pipeline.py`:
- The v1 envelope response digest now covers the combined location, sensor-catalogue and measurement responses.
- The recorded request scope now includes the sensor metadata endpoint and both pagination strategies/page sizes, as well as the latest endpoint location scope.
- The retry-stable `source_batch_ref` remains derived from extraction run plus request scope; response changes update the response digest without minting a new batch reference inside the same Airflow retry scope.
- The legacy `source_batch_id` / response snapshot metadata remains compatibility-only and is not promoted to the source occurrence reference.

### Regression coverage
Added `test_source_envelope_covers_sensor_catalogue_and_pagination_scope`:
- Asserts page size and all-pages pagination metadata.
- Asserts sensor catalogue endpoint is recorded.
- Recomputes the expected digest from all three response components.
- Changes a sensor unit definition and verifies the digest changes while the retry-stable batch reference remains unchanged.

### Validation
- OpenAQ pipeline tests: **9 passed**.
- Repository unit + integration suite (explicit command scope): **321 passed, 8 skipped, 13 deselected**.
- Repository-wide Ruff: PASS.
- Python compileall for ingestion, Spark, ML and scripts: PASS.
- Docker Compose config: PASS.
- `git diff --check`: PASS; existing LF/CRLF normalization warnings only.

### Remaining boundary
This closes a source-envelope coverage gap for the OpenAQ latest path; it does not establish the provider's sensor-ID global uniqueness or period/interval identity semantics, and does not solve cross-batch conflict detection. The registry remains unintegrated pending canonical fingerprint contracts, durable shared-registry ownership, checkpoint-safe rollout and Gate 0 approval. No live ingestion, Kafka, Bronze/Silver checkpoint, production data, database or Azure resource was changed.


## 20. OpenAQ identity semantics and latest-endpoint coverage audit (2026-12-08)

### Provider contract evidence
- OpenAQ's current Sensors documentation describes `id` as a unique identifier for each sensor. This supports the current assumption that OpenAQ sensor IDs are globally unique identifiers, subject to the provider's documented scope. The identity v1 still needs explicit period/aggregation semantics before being treated as a complete source-event key.
- The Latest resource documents both `sensorsId` and `locationsId` on returned records, supporting a future stronger identity contract that can cross-check the sensor-to-location relationship.
- Critically, OpenAQ explicitly warns that a Latest value is the last value in the series, not necessarily the most recently ingested measurement; upstream providers may report out of time order. Polling Latest does **not** guarantee complete data coverage and may miss measurements that arrive later but belong earlier in the time series.

### Impact
- Treat the current `retrieval_mode=latest` stream as periodic latest-state sampling, not a complete observation-history ingestion feed.
- Do not use Latest polling alone as evidence of complete hourly/daily historical coverage, missingness rates, or a fully reconstructable event series.
- For completeness-sensitive backfills, evaluate bounded sensor-level `/hours` or `/measurements/hourly` retrieval with explicit time windows, pagination, and period/rollup semantics. Do not switch the live endpoint until API quota, coverage, and migration behavior are validated.
- Preserve the current sensor-scoped identity v1 for compatibility; do not silently alter record IDs. A versioned identity v2 should explicitly include the provider's period/interval/rollup attributes and location cross-check after the source contract is approved.

Official provider references reviewed:
- https://docs.openaq.org/resources/sensors
- https://docs.openaq.org/resources/latest
- https://docs.openaq.org/resources/measurements

No production endpoint, identity key, dataset or historical backfill was changed as part of this audit.


## 21. Silver-to-Gold source-lineage preservation (2026-12-08)

### Finding
Gold's explicit `SILVER_SCHEMA` previously omitted every additive typed source-envelope column. As a result, Gold's notification-driven reader silently projected those fields away before aggregation. The Gold fact rows therefore had no direct source-extraction lineage, even though Silver already retained it.

### Implemented
Updated `spark/gold/aggregation.py`:
- Extended the Silver read schema with nullable source lineage fields: source batch/run references, envelope version, source dataset/type/endpoint, UTC retrieval timestamp, response SHA-256, retrieval mode and canonical envelope JSON. Historical Parquet batches remain readable because the additions are nullable.
- Added `build_source_lineage_manifest()`. It records a deterministic, sorted set of distinct source lineage entries for each Silver batch contributing to a Gold batch.
- The manifest reports total Silver rows, rows with complete lineage, rows missing/incomplete lineage, and distinct source lineage entries. Completeness requires all envelope fields used by the manifest; partial legacy records are counted as missing rather than misrepresented as fully traced.
- Writes an atomic JSON sidecar under the hidden sibling directory `<GOLD_PATH>/_source_lineage/` **before** the Gold Parquet batch is published. This ordering ensures the manifest is durable before the Gold batch's `_SUCCESS` marker can make it visible to the downstream loader. The hidden directory is excluded from PyArrow Parquet dataset discovery (verified with a local PyArrow dataset probe).
- Kept the existing Gold aggregate fact grain and Parquet fact schema unchanged. No production DWH SQL/schema, PostgreSQL loader contract, or forecast contract was changed.

### Regression coverage
Added a Spark test with duplicate complete lineage rows and a legacy row without lineage. It verifies:
- Duplicate observations collapse to one distinct source-lineage entry.
- Complete and missing lineage row counts reconcile to total Silver rows.
- Source batch reference and response digest survive into the manifest.

### Validation
- Dedicated Spark 3.5.7 Docker runner (final run after manifest ordering change): **14 passed in 26.80s**.
- Gold lightweight unit tests: **6 passed**.
- Repository unit + integration suite: **321 passed, 8 skipped, 14 deselected**. Eight skips are isolated PostgreSQL integration tests without the dedicated test DSN.
- Repository-wide Ruff: PASS.
- Python compileall: PASS.
- Docker Compose config: PASS.
- `git diff --check`: PASS; existing line-ending normalization warnings only.

### Boundary and rollout
This is a code-level, additive Silver-to-Gold provenance path, not a live production rollout. No active Gold streaming query was restarted and no Gold/Silver dataset, checkpoint, database, or Azure resource was changed. Existing Gold batches are not retroactively backfilled with lineage manifests. The Gold batch sidecar is not yet loaded into a canonical DWH lineage table; that requires the Gate 0 contract approval and a separate OLAP loader/migration design. Cross-batch identity registry integration and conflict policy remain open.

## 22. Historical OpenAQ backfill lineage and typed Silver projection (2026-12-08)

### Finding
The historical OpenAQ /sensors/{id}/hours backfill path used response-snapshot metadata but did not attach the versioned extraction-occurrence envelope. In addition, the offline JSONL-to-Silver loader retained the nested metadata map but did not project the envelope into the typed Silver lineage columns consumed by the Gold reader. This created a provenance gap specifically for historical/backfill data.

### Implemented
Updated ingestion/backfill_openaq.py:
- Each sensor/time-window request now receives a v1 source envelope.
- The extraction scope includes sensor ID, endpoint, explicit UTC time range, all-pages pagination and configured page size.
- The response digest covers the location metadata, sensor definition and complete hourly measurement response.
- The caller can pass --extraction-run-ref to resume the same extraction occurrence after process restart. Otherwise a new UUID-backed run reference is generated once per CLI invocation and printed in the summary.
- Same-run retries reuse the request-scoped source_batch_ref; changed response content is visible through a changed SHA-256 digest.

Updated ingestion/load_openaq_historical_silver.py:
- Added the same nullable typed lineage columns used by the streaming Silver/Gold reader.
- Validates the serialized source envelope and checks any flattened metadata values against it.
- Rejects partial, malformed or mismatched lineage to the existing historical audit/quarantine output.
- Preserves legacy historical records without an envelope with null typed lineage fields.

### Regression coverage
- Added backfill tests proving retry-stable occurrence identity, changed-response digest, and explicit pagination scope.
- Added offline loader tests proving typed projection, source/dataset/type/endpoint preservation, malformed flattened metadata rejection, and nullable legacy compatibility.

### Validation
- Historical loader + backfill lineage tests: 19 passed.
- Ruff on all changed backfill/loader/test files: PASS.

### Remaining boundary
This closes envelope creation and typed projection for the OpenAQ hourly backfill path, but does not itself publish or run a backfill. The offline historical loader still writes its own uniquely named batch and is not wired to the streaming Silver notification topic or production Gold loader's numeric batch ledger. No historical JSONL, Silver Parquet, Kafka topic, checkpoint, database or active service was modified. The source identity period/interval contract and cross-batch registry remain unapproved/unintegrated.
## 23. Final regression verification after historical-backfill lineage work (2026-12-08)

- Full non-Spark suite: **325 passed, 8 skipped, 14 deselected**. The 8 skipped cases require the dedicated isolated PostgreSQL integration-test DSN; those tests were previously executed successfully against a disposable PostgreSQL 16 instance.
- Dedicated Spark 3.5.7 Docker runner after Gold lineage manifest changes: **14 passed in 26.80s**.
- Focused OpenAQ historical loader/backfill lineage tests: **19 passed**.
- Gold lightweight unit tests: **6 passed**.
- Repository-wide Ruff: PASS.
- Python compileall across ingestion, Spark, ML, scripts and Airflow DAGs: PASS.
- Docker Compose configuration: PASS.
- Git diff check: PASS; existing LF/CRLF normalization warnings only.

No production ingestion or streaming query was restarted. No active Kafka topic, Silver/Gold data, checkpoint, PostgreSQL database, model artifact or Azure resource was modified. The working tree remains intentionally dirty and no commit/reset/clean/stash operation was performed.

## 24. Distributed same-batch conflict detection (2026-12-08)

### Finding
The Silver write_batch() conflict detector collected every conflicting record_id to the Spark driver and then built a Python isin() predicate. This made conflict handling driver-memory-bound: a large correction/replay batch could exhaust driver memory even though the input and conflict aggregation were distributed.

### Implemented
- Extracted mark_same_batch_conflicts() as a testable transformation.
- Conflict identities are now computed with Spark aggregation and joined back to the micro-batch using a distributed left join.
- All valid payload variants for an identity with more than one distinct fingerprint are marked invalid and routed to the existing Quarantine output.
- Non-conflicting valid records remain valid; pre-existing invalid rows remain invalid and are not mislabeled as content conflicts.
- Removed the driver-side collect() and Python isin() conflict-ID materialization from this path.
- The existing payload-aware state key remains unchanged. Distinct content variants still reach foreachBatch; exact identity+fingerprint replays remain eligible for watermark deduplication.

### Regression coverage
Added a Spark 3.5.7 regression test covering:
- Both conflicting variants are quarantined.
- An unrelated valid identity remains valid.
- An already-invalid row remains invalid without being classified as a conflict.

### Validation
- Dedicated Spark 3.5.7 Docker runner: **15 passed in 29.75s**.
- Full non-Spark suite: **341 passed, 8 skipped, 15 deselected**. The eight skipped cases are the isolated PostgreSQL registry integration tests when EAQI_IDENTITY_REGISTRY_TEST_DSN is not configured; they previously passed against a disposable PostgreSQL 16 test database.
- Repository-wide Ruff: PASS.
- Python compileall across ingestion, Spark, ML, scripts and Airflow DAGs: PASS.
- Docker Compose configuration: PASS.
- git diff --check: PASS; only existing LF/CRLF normalization warnings.

### Remaining boundary
This closes the driver-memory scalability defect in same-micro-batch conflict detection. It does not detect a correction that arrives in a later micro-batch. Cross-batch detection still requires the approved durable shared registry and a canonical fingerprint contract (particularly for Open-Meteo); the PostgreSQL adapter remains unintegrated. No active Silver query was restarted, no checkpoint or lake data was modified, and no database/cloud resource was changed.


## 25. Source payload fingerprint semantics v2 (2026-12-08)

### Finding
The previous OpenAQ fingerprint (`c1`) included value, unit, location ID and coordinates only. It did not distinguish changes in provider parameter ID, period interval/end, coverage or flags. Retrieval path (Latest versus historical) is deliberately excluded from the new content fingerprint because it is lineage, not measurement content. Open-Meteo's provisional fingerprint (`p1`) included core values/units/domain/grid/model metadata but omitted captured temporal-resolution and several stable response-contract fields.

### Implemented
- OpenAQ now emits a `c2-` conflict-detection fingerprint over the measurement value, unit, location/coordinates, provider parameter ID, interval, normalized UTC period end, coverage percentage and flag indicator. Retrieval mode is intentionally excluded because it is provenance, not measurement content.
- Open-Meteo now emits a `p2-` conflict-detection fingerprint over sorted measurement values, units, requested domain/forecast horizon, provider model, requested and returned grid coordinates/elevation, native returned time-step metadata, returned variable set, timezone/UTC offset and interpolation semantics.
- Volatile response generation time and retrieval timestamps remain excluded from payload fingerprints.
- Non-finite required numeric content returns a null fingerprint instead of failing JSON serialization. Malformed optional coverage metadata is preserved as normalized raw text so optional metadata does not crash the Spark UDF.
- The logical `record_id` contract is unchanged. Fingerprints remain provisional and are used for payload-variant detection only; they are not approved source identity or provider-vintage contracts.

### Regression coverage
- OpenAQ: same logical identity/value but different period interval yields distinct `c2-` fingerprints.
- Open-Meteo: same logical identity/value but different provider temporal resolution yields distinct `p2-` fingerprints.
- Existing payload-variant and conflict-preserving streaming tests remain in place.

### Validation
- Dedicated Spark 3.5.7 Docker runner after final fingerprint semantics (including retrieval-path exclusion): **17 passed in 32.49s**.
- Full non-Spark suite: **341 passed, 8 skipped, 17 deselected**. The 8 skips are isolated PostgreSQL integration tests without `EAQI_IDENTITY_REGISTRY_TEST_DSN`; they previously passed against a disposable PostgreSQL 16 database.
- Repository-wide Ruff: PASS; compileall: PASS; Docker Compose config: PASS; `git diff --check`: PASS. Only existing LF/CRLF normalization warnings remain.

### Rollout boundary
The fingerprint prefix and semantics changed from `c1/p1` to `c2/p2`. Do not restart Silver against the existing state checkpoint without a reviewed checkpoint compatibility/migration plan. No active query, checkpoint, Silver/Gold data, PostgreSQL database, model artifact or Azure resource was changed.

### Remaining blockers
- OpenAQ event identity (`m1`) still lacks a contract-approved interval/period key; `c2` only detects content/period metadata differences for the current logical identity.
- Cross-batch registry remains unintegrated; duplicate/conflict observations across separate micro-batches are not yet durably captured.
- Open-Meteo model vintage/issue timestamp remains unavailable in the observed response and is not synthesized.


## 26. Reject missing payload fingerprints before stateful deduplication (2026-12-08)

### Finding
The payload-aware state key is constructed with Spark `concat_ws`, which skips null values. A valid source row with a null `content_fingerprint` therefore fell back to the logical `record_id` as its state key. That could collapse distinct payload variants before `foreachBatch` and same-batch conflict detection.

### Implemented
- Added `quarantine_missing_content_fingerprints()` immediately after fingerprint calculation and before the stateful deduplication key is built.
- A row otherwise considered valid but lacking a content fingerprint is now marked invalid and routed to the existing Quarantine path.
- Already-invalid rows remain invalid and are not mislabeled as fingerprint failures.
- Added the validation error `missing canonical payload fingerprint`.
- The record identity and checkpoint state-key format were not changed.

### Regression coverage
- Added a Spark test covering valid/null fingerprint, valid/non-null fingerprint, and already-invalid/null fingerprint cases.
- The test exercises the guard transformation directly; it does not claim full cross-batch registry integration.

### Validation
- Dedicated Spark 3.5.7 Docker runner: **18 passed in 29.63s**.
- Full non-Spark suite: **341 passed, 8 skipped, 18 deselected**. The 8 skipped cases require the dedicated isolated PostgreSQL integration-test DSN; they previously passed against a disposable PostgreSQL 16 test database.
- Ruff on changed Spark/test files: PASS.
- Python compileall on changed Spark/test files: PASS.
- Docker Compose config: PASS.
- `git diff --check`: PASS; existing LF/CRLF normalization warnings only.

### Boundary
This prevents null-fingerprint rows from entering stateful deduplication. It does not resolve canonical Open-Meteo model-vintage semantics or durable cross-batch conflict capture. No active streaming query, checkpoint, Silver/Gold data, database or cloud resource was modified.


## 27. Typed registry observation adapter (2026-12-08)

### Implemented
- Added `ingestion/utils/registry_observation.py` to translate eligible typed Silver rows into the PostgreSQL registry record shape.
- The adapter currently permits only OpenAQ `openaq_measurements` with the versioned `c2-<sha256>` fingerprint. It strips the `c2-` version prefix to produce the bare lowercase SHA-256 digest required by the PostgreSQL backend.
- Open-Meteo `p2` is explicitly rejected; its provider-vintage semantics are not approved.
- Requires the persisted source-envelope `source_batch_ref` (`sbr1-<32 hex>`). It never substitutes Spark micro-batch IDs, Airflow run IDs, or Silver batch IDs.
- Normalizes timezone-aware event and observation timestamps to UTC and rejects naive timestamps.
- Added `testing/unit/ingestion/test_registry_observation.py` with 8 cases covering successful translation and all eligibility guards.

### Validation
- Focused adapter tests: **8 passed**.
- Full non-Spark suite: **349 passed, 8 skipped, 18 deselected**.
- Ruff: PASS; compileall: PASS; `git diff --check`: PASS (existing LF/CRLF warnings only).

### Boundary
This is a pure adapter primitive only. It is not called by Spark `write_batch`, Airflow, or production ingestion. It does not approve OpenAQ identity v1, establish stable source-batch refs for every retry path, or close cross-batch registry integration. No active service, checkpoint, Silver/Gold data, project database, or Azure resource was changed.

## 28. Extraction occurrence retry-scope verification (2026-12-08)

### Findings
- The local Airflow DAG passes `dag_id:run_id` into `run_ingestion`; Airflow retries of the same DAG run therefore reuse the same extraction reference.
- `run_ingestion` passes this reference into both OpenAQ Latest and Open-Meteo normalization.
- OpenAQ Latest derives an occurrence ref from the run ref plus per-location endpoint/request scope, including sensor metadata pagination.
- Open-Meteo derives an occurrence ref from the run ref plus source/dataset/endpoint and request parameters, including governorate coordinates and requested variables.
- Historical OpenAQ backfill accepts an explicit `--extraction-run-ref`; resuming the same extraction after process restart requires reusing that exact value. If omitted, a fresh reference is generated for that CLI invocation.

### Regression tests added
- Open-Meteo retries preserve the occurrence reference when retrieval time changes.
- Open-Meteo response digest changes when provider payload content changes while the occurrence reference remains stable.
- Open-Meteo source and governorate request scopes produce distinct occurrence refs.
- Existing OpenAQ Latest test verifies same-run retry stability and new-run separation.

### Validation
- Focused OpenAQ/Open-Meteo/registry adapter tests: **29 passed**.
- Full non-Spark suite: **351 passed, 8 skipped, 18 deselected**.
- Ruff: PASS; compileall: PASS; `git diff --check`: PASS (existing LF/CRLF normalization warnings only).
- Eight skipped tests are PostgreSQL integration tests requiring the isolated test DSN; they passed previously against a disposable PostgreSQL 16 instance.

### Remaining boundary
This validates deterministic reference derivation and the local Airflow argument path. It does not prove end-to-end Kafka retry idempotency or durable registry observations. Historical backfill resume still depends on the operator reusing the saved extraction reference. No external API calls, active services, checkpoints, Silver/Gold data, databases, or cloud resources were touched.

## 29. Registry observation provenance enforcement (2026-12-08)

### Implemented
- Hardened `ingestion/utils/registry_observation.py`: a valid-looking flattened `source_batch_ref` is no longer sufficient.
- The adapter now requires `source_envelope_json`, parses it and validates it through the shared versioned envelope validator.
- It cross-checks typed Silver `source`, `source_dataset`, `source_batch_ref` and `extraction_run_ref` against the envelope before creating a registry observation.
- Missing, malformed and mismatched envelopes are rejected before the PostgreSQL registry can be called.
- Added regression tests for malformed envelopes and mismatches in batch/run references.

### Validation
- Focused OpenAQ/Open-Meteo/registry adapter tests: **32 passed**.
- Full non-Spark suite: **354 passed, 8 skipped, 18 deselected**.
- Ruff: PASS; compileall: PASS; `git diff --check`: PASS (existing LF/CRLF normalization warnings only).
- PostgreSQL integration tests are skipped without the isolated test DSN; the same eight tests previously passed against disposable PostgreSQL 16.

### Boundary
This improves the safety of a future registry call but is not registry integration. The adapter remains opt-in and uncalled from streaming/Airflow. No services, checkpoints, production data, database schemas or Azure resources were changed.

## 30. Bounded Spark-to-PostgreSQL registry capture primitive (2026-12-08)

### Implemented
- Added `ingestion/utils/registry_capture.py`: bounded chunk submission, full-chunk validation before DB writes, status aggregation, and fail-closed exception propagation.
- Added `spark/silver/registry_capture.py`: opt-in `foreachPartition` adapter for OpenAQ only; validates required Silver columns and requires `spark.sql.session.timeZone=UTC` before interpreting Spark timestamps as UTC.
- No driver-side `collect()` and no per-record database call. One PostgreSQL transaction per chunk.
- Retry model is idempotent for already committed chunks; earlier chunks may remain committed if a later chunk fails. This is documented as chunk atomicity, not full micro-batch atomicity.
- Durable registry capture is designed to run before same-batch conflict quarantine/deduplication so all distinct variants are retained.
- Added `testing/unit/ingestion/test_registry_capture.py` and `testing/unit/spark/test_registry_capture.py`.

### Validation
- Registry capture + envelope adapter + Spark timestamp mapping focused tests: **21 passed**.
- Full non-Spark suite: **364 passed, 8 skipped, 18 deselected**.
- Dedicated Spark 3.5.7 test runner: **18 passed**.
- Ruff: PASS; compileall: PASS; `git diff --check`: PASS (existing LF/CRLF normalization warnings only).
- Eight skipped tests require `EAQI_IDENTITY_REGISTRY_TEST_DSN`; they previously passed against the disposable PostgreSQL 16 test database.

### Not yet closed
- The capture primitive is not invoked by active `write_batch`, Airflow, or streaming queries.
- No production DSN, feature flag, schema migration, role/grant, or DB connection was added.
- Production integration remains blocked by Gate 0 and unresolved source-contract, ownership/security, retention, HA/recovery, and operational approvals.
- No active services, production data, checkpoints, project databases, or Azure resources were changed.
## 31. Source-envelope transport and registry-capture placement audit (2026-12-08)

### End-to-end code-path findings
- OpenAQ Latest builds one v1 envelope per location request. Its response digest includes the location metadata, sensor catalogue and complete latest-measurements response; the occurrence reference is derived separately from the stable Airflow extraction run and request scope.
- Open-Meteo builds one v1 envelope per source/governorate response when an extraction-run reference is supplied. The current Airflow/local orchestration path supplies that reference.
- The Kafka producer serializes the complete normalized record with `json.dumps`; it does not project or strip metadata keys. Bronze stores the Kafka value as the original UTF-8 JSON string in `raw_value`, so the nested `source_envelope_json` survives without a Bronze schema change.
- Silver parses the envelope from the existing metadata map, validates the core contract and flattened metadata equality, and projects typed lineage fields. The registry observation adapter additionally parses and validates the full JSON envelope before producing a PostgreSQL observation.
- The registry capture primitive accepts the post-stateful-dedupe DataFrame, but it is not invoked by `write_batch`. The correct future insertion point is inside `write_batch` before `mark_same_batch_conflicts`, so every distinct fingerprint variant that survives the payload-aware state key is registered before quarantine. It must not be placed after conflict marking or valid-row filtering.
- The stateful dedupe key is logical `record_id` + `content_fingerprint`; distinct content variants are not collapsed by the state operator. Exact identity/content replays within the watermark are suppressed before `foreachBatch`, which is consistent with registry idempotency for identical content, but does not provide a complete long-term history on its own.
- Registry same-batch classification is based on the persisted source `batch_ref`, not Spark partition or chunk identity. Therefore, different fingerprints for the same logical identity and same extraction occurrence remain same-batch observations even when processed in separate executor partitions/chunks. The first observation for a previously unseen identity can be classified `NEW_IDENTITY`; subsequent distinct variants in that same source batch are classified as same-batch conflicts. The existing Silver conflict detector remains responsible for quarantining all variants together.

### Operational boundary / unresolved
- Kafka producer delivery remains at-least-once; producer retries and task retries can create duplicate deliveries. Stable record keys and registry idempotency help classification, but do not create broker-side exactly-once semantics.
- No live Kafka message was published, no active Bronze/Silver query was restarted, and no registry call was inserted into `write_batch`.
- OpenAQ identity scope and period semantics remain contract-review items. The current `m1` identity does not encode the distinction between raw measurements and hourly rollups; source endpoint/interval semantics still need approval before production registry enforcement.
- Open-Meteo `p2` remains excluded from registry capture because provider model-vintage semantics are not qualified.
- Gate 0, database ownership/security, retention, HA/recovery and rollout/checkpoint compatibility approvals remain open.

### Validation
- Full non-Spark unit suite: **348 passed, 8 skipped, 18 deselected**.
- Dedicated Spark 3.5.7 runner: **18 passed**.
- Ruff: PASS.
- The eight skipped tests require `EAQI_IDENTITY_REGISTRY_TEST_DSN`; they are integration tests and were previously run successfully against a disposable PostgreSQL 16 database.

## 32. OpenAQ Bronze-to-registry contract-path regression (2026-12-08)

### Regression added
- Added a Spark 3.5.7 integration-style regression that builds a valid OpenAQ v1 source envelope, serializes it into the Bronze raw JSON record, runs the real Silver Bronze parser, converts the resulting Spark row using the registry-capture UTC timestamp adapter, and validates the final observation with the real registry observation adapter.
- The test asserts the source batch reference, dataset, source type, c2 fingerprint conversion, source code and UTC event time survive the complete in-process contract path.
- Updated the isolated Spark test container to mount the ingestion package read-only. The container remains network-isolated and read-only; this adds test imports only and does not connect to Kafka, PostgreSQL or live services.

### Validation
- Dedicated Spark 3.5.7 runner: **19 passed**.
- Ruff: PASS; compileall: PASS; Spark test Compose config: PASS; `git diff --check`: PASS (existing line-ending normalization warnings only).
- Full non-Spark suite from the preceding verification: **348 passed, 8 skipped, 18 deselected**.

### Boundary
This validates envelope transport and conversion through the code contracts, not a live Kafka/Bronze stream or PostgreSQL write. Registry capture remains intentionally unwired pending Gate 0 and database/source-contract approvals. No active project services, checkpoints, databases, production data or Azure resources were changed.

## 33. Spark executor PostgreSQL dependency and real partition-to-PostgreSQL acceptance (2026-12-08)

### P0 issue discovered by executor-level test
- The first real `foreachPartition` execution failed inside the Spark Python worker with `ModuleNotFoundError: psycopg`. The PostgreSQL adapter existed on the project side, but the Apache Spark runtime image did not include psycopg 3. A driver-side import or unit test could not reveal this executor-only dependency gap.
- Added a pinned runtime dependency file `spark/requirements-runtime.txt` with `psycopg[binary]==3.2.9`.
- Updated both `infra/docker/spark.Dockerfile` and the isolated `infra/docker/spark-test.Dockerfile` to install the shared runtime dependency. This ensures the DB driver is available in Spark driver and executor Python environments.
- Added a Spark worker smoke test that imports psycopg from inside a real Spark Python worker, not merely from the driver process.

### Real Spark-to-PostgreSQL integration test
- Added a gated integration test using `EAQI_SPARK_REGISTRY_TEST_DSN`. It refuses to run unless `current_database()` is exactly `eaqi_identity_registry_test` and the draft schema exists.
- Created a temporary PostgreSQL 16 container and isolated Docker bridge network with no project volume and no host-published database port. Applied the NOT-FOR-APPLY SQL draft only to that disposable database.
- Executed the real Spark `capture_openaq_registry_observations()` path with two Spark partitions, one row per partition. Both rows used the same dataset-scoped identity and persisted source batch reference but different valid `c2` content fingerprints.
- Verified both distinct fingerprints and both source-batch observations were persisted under one identity: **1 identity, 2 fingerprints, 2 batch observations**.
- This confirms the registry row lock and uniqueness model preserve both variants when separate Spark partitions concurrently submit different content for the same source identity/source batch. It does not make the entire Spark micro-batch atomic; transactions remain bounded per partition chunk.
- After the test, verified all three registry tables were empty (`0,0,0`), then removed the disposable PostgreSQL container and Docker network.

### Validation
- Real Spark 3.5.7 + disposable PostgreSQL 16 integration run: **23 passed**.
- Spark worker psycopg import smoke test: PASS.
- Production Spark Docker image build: PASS; image-level psycopg import reported **3.2.9**.
- Full non-Spark unit suite: **348 passed, 8 skipped, 23 deselected**.
- Ruff: PASS; compileall: PASS; main Compose config: PASS; Spark test Compose config: PASS; `git diff --check`: PASS (existing line-ending normalization warnings only).

### Boundary
- Only the Docker image definitions and pinned runtime dependency were changed; the production Spark image was built under a validation tag but no running Spark service was recreated or restarted.
- The PostgreSQL integration test used only the disposable database. No project database, persistent volume, active stream, checkpoint, Bronze/Silver/Gold data, or Azure resource was modified.
- Registry capture remains intentionally unwired from `write_batch` and Airflow until Gate 0, canonical OpenAQ identity/fingerprint semantics, schema ownership/security, retention, HA/recovery, and production rollout approvals are complete.

## 34. Concurrent same-source-batch variant classification (2026-12-08)

- Added a PostgreSQL integration regression that starts two independent registry writers simultaneously using a barrier. Both register different fingerprints for the same dataset-scoped identity and the same persisted source batch reference.
- Against the disposable PostgreSQL 16 database, the concurrent statuses were exactly one `NEW_IDENTITY` and one `CONTENT_CONFLICT_SAME_BATCH`; both fingerprints and both batch observations remained persisted.
- PostgreSQL identity-registry integration suite: **9 passed**.
- Verified cleanup left `identity`, `fingerprint`, and `batch_observation` at **0 rows each**, then removed the disposable database container and Docker network.
- This specifically validates classification across separate transactions/partition-like writers, complementing the real Spark two-partition capture test. It does not change the production integration boundary: the registry remains opt-in and unwired.

## 35. Final verification snapshot after executor dependency fix (2026-12-08)

- Full non-Spark suite: **348 passed, 9 skipped, 23 deselected**. All nine skips are PostgreSQL integration tests when no disposable test DSN is configured.
- PostgreSQL 16 identity-registry integration suite, including the new concurrent same-source-batch variant case: **9 passed** against the isolated disposable database.
- Spark 3.5.7 suite with the disposable PostgreSQL integration DSN configured: **23 passed**, including the actual Spark partition writer, two-partition same-identity/different-fingerprint persistence, and Spark worker psycopg import.
- Ruff: PASS; compileall: PASS; main and Spark-test Compose configuration: PASS; `git diff --check`: PASS (line-ending normalization warnings only).
- Disposable PostgreSQL test container/network were removed and their tables were verified empty before removal.
- No production service was restarted, no production database/checkpoint/data was modified, and no Git reset/stash/commit/cleanup was performed.

## 36. Spark registry replay idempotency under PostgreSQL (2026-12-08)

- Extended the real Spark-to-PostgreSQL integration test to execute the same two-partition capture a second time, simulating a retry after the first execution committed.
- Re-read the disposable PostgreSQL registry after replay and confirmed counts remained exactly **1 identity, 2 fingerprints, 2 batch observations**; no duplicate observations were created.
- Targeted Spark 3.5.7 + PostgreSQL 16 replay integration test: **1 passed**.
- Confirmed cleanup returned all registry tables to **0 rows** before removing the disposable database container/network.
- Ruff, compileall and `git diff --check`: PASS.

## 37. Spark registry partial-commit failure injection and replay recovery (2026-12-08)

- Added a gated Spark 3.5.7 + PostgreSQL 16 failure-injection test. It creates one Spark partition with two records and a PostgreSQL trigger that deliberately rejects the second fingerprint insert.
- With `chunk_size=1`, the first chunk commits, the second chunk fails, and the Spark action propagates the failure. The disposable registry showed exactly **1 identity, 1 fingerprint, 1 batch observation** after the failure; the failed second transaction left no partial rows.
- Removed the injected trigger and replayed the complete partition. The already-committed first observation was idempotently recognized and the second observation was inserted. Final counts: **1 identity, 2 fingerprints, 2 batch observations**.
- This directly validates the documented semantics: transactions are atomic per chunk, not per Spark micro-batch; a failed partition may leave earlier chunks committed, and retry safely completes the missing observations.
- Full Spark 3.5.7 suite with both disposable PostgreSQL integration tests enabled: **24 passed**.
- Verified all registry tables were empty (**0,0,0**) after test cleanup, then removed the disposable PostgreSQL container and Docker network.

## 38. Gold notification transient-failure handling (2026-12-08)

### P0 defect
- `spark/gold/aggregation.py::process_notifications` previously caught every exception, wrote a DLQ entry, and returned successfully. Structured Streaming could then commit the Kafka notification offsets even when the actual failure was transient (for example, a temporary filesystem/object-store outage or Spark read/write error). That could strand a valid Gold batch in DLQ instead of allowing normal Kafka retry/recovery.

### Fix
- Added `PermanentNotificationError` for deterministic notification/data-contract failures: malformed fields, unknown dataset, invalid batch ID, empty row count, mismatched Silver path, and a committed Silver batch whose persisted row count disagrees with its notification.
- Only `PermanentNotificationError` is written to the Gold DLQ.
- Unexpected/operational exceptions (including missing commit marker timeout and Spark/storage failures) are logged and re-raised from `foreachBatch`, preventing successful checkpoint advancement and preserving retry semantics.
- If writing the DLQ itself fails, that exception also propagates; the notification is not silently acknowledged.

### Regression tests and validation
- Added tests that permanent contract errors are dead-lettered and transient operational errors propagate without a DLQ write.
- Gold aggregation unit tests: **8 passed**.
- Full non-Spark unit suite: **350 passed, 9 skipped, 24 deselected**. The nine skips are PostgreSQL integration tests when no disposable DSN is configured.
- Full Spark 3.5.7 suite with disposable PostgreSQL integration enabled: **24 passed**.
- Ruff: PASS; compileall: PASS; main Compose config: PASS; Spark-test Compose config: PASS; `git diff --check`: PASS (existing line-ending normalization warnings only).
- No production service, Kafka topic, streaming checkpoint, project database, lake data, or Azure resource was modified. No Git reset/stash/commit was performed.

## 39. Gate 0A/0B decision package and Open-Meteo provider metadata (2026-12-08)

### Gate package
- Added docs/architecture/GATE0_CLOSURE_DECISION_REGISTER_2026-12-08.md, splitting the original Gate 0 into Gate 0A (restricted internal data-contract freeze) and Gate 0B (cloud/production go-live).
- Added docs/architecture/dwh/contracts/open_meteo_provider_provenance_contract_v0.1.yaml.
- The decision register documents D1–D15 dispositions, eligible/excluded data, Gold product families, source rights restrictions, cloud security controls and explicit owner approvals.
- No Gate 0 approval status was changed by the implementation agent.

### CAMS Global metadata capture
- Added configurable Open-Meteo CAMS Global metadata endpoint in ingestion/config/settings.py.
- Air Quality client fetches metadata once per client instance, validates numeric epoch timestamps and positive cadence/update intervals, converts run/availability/data-end times to UTC, and records metadata status/source.
- Metadata API failures are fail-soft for source ingestion but explicitly mark model metadata unavailable; downstream DWH gates must reject claims requiring unavailable model metadata.
- Live read-only project-environment verification returned latest model initialization 2026-12-08T00:00:00Z, availability 2026-12-08T09:58:37Z, native temporal interval 3600 seconds, update interval 43200 seconds and data end 2026-12-13T01:00:00Z.
- The metadata endpoint reports the latest published CAMS Global run, not an immutable run binding to each individual forecast response. The code records metadata_binding_status=latest_model_metadata_not_bound_to_individual_response; exact response-vintage/skill claims remain prohibited.
- Normalizer projects metadata and derives interpolation semantics by comparing provider native cadence with returned API cadence. Open-Meteo Weather Best Match remains without concrete model/run identity.
- Updated provisional p2 payload fingerprint to include model-run/cadence metadata while excluding metadata observation time.

### AQI contract
- Added Spark assertion that us_aqi and us_aqi_pm2_5 survive Bronze parsing into Silver record data.
- Consumer semantics must explicitly label these as US AQI, not Egyptian regulatory AQI.

### Validation
- Focused Open-Meteo client/provenance tests: 14 passed.
- Full non-Spark suite: 353 passed, 9 skipped, 25 deselected.
- Spark 3.5.7 suite: 23 passed, 2 skipped (disposable PostgreSQL registry integration DSN not configured in this run; separate PostgreSQL acceptance tests were previously passed).
- Ruff, compileall, Compose config, YAML parse and git diff check: PASS.
- Pre-schema contract validator: PRE_SCHEMA_ARTIFACTS_VALID=YES, SCHEMA_FREEZE_GO=NO.

### Remaining approvals/blockers
- D5 data-rights/public redistribution remains unapproved. OpenAQ terms require compliance with underlying provider terms and attribution; the current CAPMAS 2017 ArcGIS metadata does not expose an explicit redistribution license.
- D8 batch identity vector needs owner sign-off.
- D3/D14 metadata snapshot history needs approved persistent destination, retention and owner.
- D10 requires subscription/region/budget/CIDR/VPN/private DNS/managed identity/RBAC/recovery decisions.
- Gold contracts and registry production integration remain blocked.
- No production services, checkpoints, lake data, project databases or Azure resources were modified.


## Gate 0A execution update — read-only validation pass (2026-12-08)

### Completed in this pass
- Re-ran `scripts/verify_dwh_pre_schema_contracts.py`: YAML/JSON contract artifacts, 27-governorate crosswalk coverage, source registry, metric map, UM003 quarantine, source-type separation, AQI mapping, geography policy, manifest schema/sample and publication/partition rules all PASS. Result remains `PRE_SCHEMA_ARTIFACTS_VALID=YES`, `SCHEMA_FREEZE_GO=NO`.
- Re-ran `scripts/verify_dwh_geography.py`: all 27 CAPMAS_ADMIN1_2017 seed codes/names match the crosswalk; all three current OpenAQ locations resolve to exactly one polygon. Result `GEOGRAPHY_REFERENCE_VALID=YES`. Vintage and redistribution rights remain unresolved.
- Re-ran the live database separation audit: OLTP/OLAP identities and role isolation PASS; OLTP has 11 operational tables; OLAP has 37 analytical table relations and 15 analytics views; no cross-server FDW/dblink objects; least-privilege role checks PASS. Result `DATABASE_SEPARATION_VERIFIED`.
- Re-ran the live OLAP source registry audit: OpenAQ, Open-Meteo Air Quality and Open-Meteo Weather are present with expected source types and active flags. Result `LIVE_OLAP_SOURCE_REGISTRY=PASS`.
- `git diff --check` completed without whitespace errors (Git emitted only line-ending normalization warnings).

### Validation limitation discovered
- The OpenAQ schema compatibility script currently hardcodes `data/silver/openaq_measurements`. That path contains no Parquet files in this checkout, so the rerun stopped with `FileNotFoundError`. This is an audit-path/data-location mismatch, not evidence that source schemas are compatible or incompatible. The previously recorded 20,429-row/two-schema result is historical evidence and must be revalidated against the authoritative current Silver location before schema freeze.
- The current checkout contains extensive local Bronze, Quarantine and checkpoint data; no such data, checkpoints, databases, services or Azure resources were modified in this pass.

### Scope correction
- Azure subscription/network/Managed Identity readiness belongs to Gate 0B and is excluded from the current LinkedIn-only objective. It must not be used as a blocker for restricted local/internal Gate 0A contract review.
- Gate 0A remains open: boundary provenance/redistribution terms, OpenAQ source-label policy implementation and owner sign-off, provider/model provenance and cadence semantics, exact consumer contracts, and the current Silver source-schema compatibility evidence remain to be closed.
- No DWH SQL schema was applied or frozen. No production registry integration was enabled.


## Gate 0A follow-up — authoritative Silver availability and validator hardening (2026-12-08)

- Inspected the running Spark runtime's configured lake at `/opt/project-data/silver`: **0 active/non-prototype Silver Parquet files** were present. The only 38 Parquet files are isolated DWH prototype outputs under `silver/dwh_prototype/run_20261207_01` and `run_20261208_02`. They are not a substitute for the production/streaming OpenAQ Silver dataset and were not used for compatibility claims.
- Confirmed the earlier host-side failure was caused by the audit script's hard-coded local `data/silver/openaq_measurements` path. Updated `scripts/verify_dwh_source_schema_compatibility.py` to accept `--source-dir` or `EAQI_OPENAQ_SILVER_PATH`, return an explicit `NOT_RUN_SOURCE_PATH_MISSING` / `NOT_RUN_NO_ACTIVE_DATA` status instead of an unhandled exception, and only select optional `ingestion_date` / `batch_id` columns when present in the unified schema.
- The validator now correctly refuses to report compatibility without authoritative Parquet inputs. A successful runtime compatibility result is still pending; no prototype rows were substituted and no Silver data was created or modified.
- Corrected the pre-schema validator output so it describes the OpenAQ union policy as defined but runtime-unverified, and explicitly identifies active Silver physical-schema evidence as an open Gate 0A item. Azure Gate 0B is reported separately as out of scope for the LinkedIn objective.
- Re-ran pre-schema artifact validation: `PRE_SCHEMA_ARTIFACTS_VALID=YES`; `SCHEMA_FREEZE_GO=NO`.
- Re-ran geography validation: `GEOGRAPHY_REFERENCE_VALID=YES`, 27/27 reference codes/names match and all three current OpenAQ locations resolve to one polygon. The 2017 boundary vintage and redistribution rights remain unresolved.
- Full non-Spark unit suite: **353 passed, 9 skipped, 25 deselected**. The nine skips are gated PostgreSQL integration tests requiring the isolated test DSN. Ruff, compileall, Docker Compose config validation and `git diff --check` passed.
- No active service, streaming query, database, checkpoint, Bronze/Silver/Gold dataset, Azure resource or Git history was modified. Existing dirty Git changes were preserved.

### Remaining Gate 0A closure items
1. Restore/produce an authoritative OpenAQ Silver dataset through the normal approved ingestion path, then run the physical schema union/row-ID uniqueness audit against it; do not seed from prototype data.
2. Obtain owner approval for OpenAQ source-label conflict handling, fail-closed timestamp policy, canonical batch-ID test vector, low-volume partition exception, US AQI consumer semantics and metadata snapshot retention.
3. Resolve source-provider and CAPMAS boundary data rights/provenance for the intended internal use and any public showcase assets.
4. Freeze exact DWH consumer contracts only after the above evidence and approvals are recorded.

**Disposition: Gate 0A remains OPEN / READY FOR OWNER REVIEW. Gate 0B is OUT OF SCOPE. DWH schema freeze remains NO-GO.**


## Gate 0A follow-up — schema-audit regression coverage (2026-12-08)

- Added `testing/unit/dwh/test_source_schema_compatibility.py` with isolated temporary Parquet fixtures. The tests exercise missing source path, empty source directory, permissive union across physical schema variants, optional lineage columns present in only some files, duplicate record IDs and null record IDs.
- Targeted regression suite: **5 passed**. The fixtures are synthetic and exist only under pytest temporary directories; they are not presented as authoritative Silver evidence.
- Ruff check and compileall for the validator/test passed. Pre-schema artifact validator re-run: `PRE_SCHEMA_ARTIFACTS_VALID=YES`, `SCHEMA_FREEZE_GO=NO`.
- This closes a test-coverage gap in the audit utility only. It does not close the live physical-schema evidence item: authoritative active OpenAQ Silver Parquet remains unavailable (0 active/non-prototype files in the configured runtime lake).
- No source lake files, services, streaming queries, databases, checkpoints, Azure resources or Git history were modified.


## Gate 0A follow-up — controlled OpenAQ Silver evidence (2026-12-08)

- User authorized continued execution. To avoid reactivating the stopped legacy Silver Structured Streaming writer or touching its checkpoint, used the repository's bounded historical export + immutable Silver loader path instead. No Kafka publishing was enabled.
- Rebuilt the one-off ingestion image from the current repository code. Queried OpenAQ v3 for Egypt locations/sensors and the most recent seven-day window for PM2.5 history only. The API returned 4 locations; 4 PM2.5 sensors were seen, 2 inactive sensors were skipped outside the window, 1 sensor lacked complete history metadata and was skipped, and 1 active sensor returned 168 hourly records. Export run ref: `openaq_historical_backfill:315d39f5-c323-4ab2-a1c3-17d8af8636c3`.
- Dry-run of the offline Silver loader classified all **168/168 records as accepted**, with 0 exact duplicates, 0 conflicts and 0 invalid rows. Wrote an immutable batch to `/opt/project-data/silver/openaq_measurements/batch_id=gate0a_openaq_recent_7d_20261208_01`; the batch contains one Parquet file and 168 rows. Source data is historical OpenAQ content; it was not published to Kafka or any public destination.
- Physical schema audit against the actual Silver batch: `SOURCE_SCHEMA_COMPATIBILITY=PASS`; 168 rows read from 1 Parquet file; all record IDs non-null and unique; `event_time=timestamp[us]`; optional `ingestion_date` and `batch_id` are present. The audit did not rewrite the Parquet file.
- Canonical OpenAQ Silver projection: PASS for all 168 rows. All rows are PM2.5 from location 6528506 / sensor 17538372, covering 2026-12-01 10:00 UTC through 2026-12-08 09:00 UTC. The source governorate label is null for these rows; therefore this batch provides no empirical source-label-conflict cases and must not be represented as Egypt-wide coverage.
- Hardened the compatibility validator to accept both Parquet timestamp microsecond and nanosecond physical types. Regression suite now tests a mixed us/ns schema union as well as optional columns, missing/empty paths, duplicate IDs and null IDs: **5 passed**; Ruff passed.
- Updated the draft Silver contract to accept the two observed timestamp precisions and to mark the old 20,429-row count as historical pre-reset evidence, not a current acceptance target. Current row counts must be reconciled from Parquet footers.
- The physical audit is now proven for one actual historical Silver schema variant. Actual mixed streaming-vs-historical schema compatibility remains only partially evidenced until a current Spark Structured Streaming Silver batch is produced; the streaming service remains stopped and its checkpoint was not touched.
- No services were restarted, no active stream/checkpoint was modified, no database/Azure resource was changed, no files were deleted, and Git history/working-tree changes were preserved.

**Disposition:** OpenAQ historical Silver physical schema evidence: PASS (one actual variant). Cross-variant runtime evidence: PARTIAL / pending streaming output. Gate 0A remains OPEN; DWH schema freeze remains NO-GO; Gate 0B remains OUT OF SCOPE.


## Gate 0A follow-up — canonical OpenAQ provenance projection defect fixed (2026-12-08)

- Audited the actual 168-row historical Silver batch against the canonical read-time DWH projection and found a material field-mapping defect: the normalizer stores provider, owner and license details as JSON in `location_provider_json`, `location_owner_json`, and `location_licenses_json`, while the reader expected flattened keys. It also looked for `timezone` / `is_monitor` instead of the actual `location_timezone` / `location_is_monitor` keys. The projection therefore silently returned null provenance despite the source Silver retaining it.
- Fixed `ingestion/utils/openaq_silver_reader.py` to parse and validate the actual nested JSON metadata, derive provider/owner/license attribution, read the actual timezone/monitor/mobile keys, retain full provider/owner/license JSON snapshots, and project location/sensor names and sensor parameter metadata. Backward compatibility for older flattened fields is retained. Malformed nested JSON now fails closed instead of silently losing provenance.
- Expanded `testing/unit/ingestion/test_openaq_silver_reader.py` to cover the actual normalized nested metadata contract, complete provider/owner/license preservation, timezone and monitor/mobile fields, legacy flattened fallback, malformed JSON rejection, schema evolution, duplicate IDs and empty inputs. Targeted tests: **5 passed**.
- Re-ran the canonical projection against the real Silver batch: **168/168 rows projected** with provider AirGradient, owner Walkthru Earth, license CC BY 4.0, attribution Walkthru Earth, timezone Africa/Cairo, `is_monitor=false`, and `is_mobile=false`. Full JSON metadata is retained. The source governorate label is null for all 168 rows; no source-label conflict case is present in this sample.
- Full non-Spark unit suite after the fix: **360 passed, 9 skipped, 25 deselected, 1 warning**. Ruff, compileall, pre-schema artifact validation, Docker Compose config validation and `git diff --check` passed. Pre-schema result remains `PRE_SCHEMA_ARTIFACTS_VALID=YES`, `SCHEMA_FREEZE_GO=NO`.
- This closes the canonical reader's silent provider/owner/license/timezone/monitor metadata-loss defect. It does not approve source rights, the CAPMAS boundary release, source-label conflict policy, DWH contracts or production schema freeze.
- No source Parquet was rewritten, no services or streaming queries were restarted, no checkpoint/database/Azure resource was modified, no files were deleted, and Git history/working-tree changes were preserved.


## Gate 0A follow-up — source rights evidence review (2026-12-08)

- Reviewed current official OpenAQ Terms of Use, OpenAQ license resource documentation, OpenAQ location resource documentation, and the official CAPMAS 2017 ArcGIS layer metadata.
- OpenAQ requires registered/authorized API access and OpenAQ attribution; users must independently comply with underlying provider terms. OpenAQ states it aggregates data believed available for redistribution but disclaims assurance against third-party claims. License metadata is location-specific and includes redistribution/modification/attribution fields; do not infer one location's license for all sources.
- The actual 2026-12-08 batch metadata identifies location 6528506 as provider AirGradient, owner Walkthru Earth, CC BY 4.0, attribution Walkthru Earth, Africa/Cairo, non-reference monitor and non-mobile. This is API metadata, not a legal determination.
- CAPMAS 2017 ArcGIS layer metadata identifies CAPMAS as provider but has blank Description and Copyright Text and exposes no explicit redistribution license in the inspected metadata; last data edit is 2020-07-21. No public redistribution right is inferred.
- Created docs/architecture/dwh/SOURCE_DATA_RIGHTS_REVIEW_2026-12-08.md with official sources, evidence, limitations and LinkedIn publication controls. The current boundary snapshot remains restricted to internal engineering tests pending authoritative reuse terms. LinkedIn outputs should be self-authored diagrams/code and eligible aggregates only; no raw payloads, bulk data or CAPMAS geometry.
- Gate 0A source rights item remains open for authoritative CAPMAS terms and per-location source-license verification. This review is not legal advice, owner sign-off or public redistribution approval.


## Gate 0A follow-up — live OpenAQ license metadata (2026-12-08)

- Queried the official authenticated OpenAQ v3 license endpoint for license ID 41, referenced by the only location in the controlled Silver batch. Response: CC BY 4.0; attribution required; commercial use allowed; modification allowed; redistribution allowed; share-alike not required; source URL https://creativecommons.org/licenses/by/4.0/.
- The location license metadata reports an effective start date of 2023-07-15 and no end date, with attribution name Walkthru Earth. This evidence applies only to location 6528506 / sensor 17538372 in the 168-row sample; it is not a blanket license for all OpenAQ Egypt locations or all project datasets.
- Updated SOURCE_DATA_RIGHTS_REVIEW_2026-12-08.md with the live endpoint evidence. OpenAQ platform attribution remains required in addition to following the provider-specific license attribution. CAPMAS boundary rights remain unresolved.


## Refreshed Gate 0A decision status — after 2026-12-08 evidence updates

| Decision | Current technical disposition | Remaining approval / limitation |
|---|---|---|
| D1 source-label conflict | Prototype uses exact-one point-in-polygon for conformed governorate, preserves original source label, and sets a conflict flag only when a non-null label differs after known alias normalization. The 168-row current sample has a null source label, so it does not exercise a conflict case. | Owner confirms the proposed semantics; CAPMAS vintage/rights remain a separate restriction. |
| D2 UM003 | Remains raw/quarantine and excluded from conformed metrics. | Provider clarification required before mapping. |
| D3/D14 metadata | Canonical reader now correctly extracts provider/owner/license names, timezone, monitor/mobile flags, sensor metadata, and retains complete provider/owner/license JSON. Snapshot builder exists. | Persistent append-only history subject, operational owner and retention are not implemented/approved. |
| D5 rights | Live OpenAQ license ID 41 for location 6528506 reports CC BY 4.0, attribution required, redistribution/modification/commercial use allowed, no share-alike; attribution Walkthru Earth. | Applies only to this location/sensor and effective date range. CAPMAS 2017 layer still exposes no explicit redistribution license; no boundary geometry publication. |
| D6/D12 model provenance | CAMS Global metadata and cadence are captured as latest metadata, not bound to each forecast response. | Exact response-vintage/model-run verification remains unavailable; weather Best Match model identity remains nullable. |
| D7 time | OpenAQ rejects missing, naive or non-zero-offset event instants; Open-Meteo UTC response metadata is validated; Cairo is reporting-only via IANA timezone. | Owner accepts fail-closed behavior. |
| D8 batch identity | Executable canonical test vector passes. Expected batch ID: b1-8ae55d4ac48348fcaea93600; SHA-256: 8ae55d4ac48348fcaea93600f7528ccf530c28dfecaff0c578358699ec308ae9. | Owner signs the exact canonicalization/vector. Not wired to production publication. |
| D9 partitioning | UTC event year/month; low-volume exception is one compacted file per dataset/month; avoid high-cardinality partitions. | Owner accepts exception and future re-profiling trigger. |
| D10 Azure | OUT OF SCOPE for LinkedIn-only objective. | Reopen only if objective changes to hosted production. |
| D11 source registry | Three-source registry reconciled against live OLAP seed. | Re-audit only if source set changes. |
| D13 AQI | US AQI fields are preserved distinctly from pollutant mass concentrations; never label as Egyptian regulatory AQI. | Owner approves dashboard wording and consumer semantics. |
| D15 OpenAQ schema | One actual historical Silver Parquet schema (168 rows, timestamp[us]) passed physical read/ID audit; mixed us/ns schema union and optional fields are covered by regression tests; canonical projection preserves provider provenance. | Runtime compatibility across actual streaming and historical Parquet variants remains unverified because the legacy Silver streaming writer is intentionally stopped. |

**Current Gate 0A posture:** technical evidence improved; owner approvals and cross-variant streaming evidence remain open. Do not freeze DWH SQL or wire the registry into production until these gates are resolved. Gate 0B remains out of scope.


## Gate 0A follow-up — mixed historical/Spark writer schema union verified (2026-12-08)

- Created an isolated, guarded probe script: scripts/probe_silver_batch_writer.py. It can write only to dedicated staging/probe roots, imports the current Spark Silver parser and foreachBatch writer functions, and suppresses Kafka notifications.
- Exported a separate bounded eight-day OpenAQ PM2.5 window (192 rows) and selected two unique pre-window source records (2026-11-30 10:00Z and 11:00Z). Wrapped the real normalized records in a temporary Bronze Parquet envelope with synthetic Kafka offsets/timestamps; original source envelope and provider metadata were preserved.
- Ran Spark 3.5.7 local mode through the current parse_bronze_records + write_batch code: 2 input, 2 valid, 0 invalid, 0 quarantined. Output is isolated under /opt/project-data/silver_probe_20261208; no Kafka notification was published.
- Combined the two Spark writer Parquet outputs with the 168-row historical Silver batch in an isolated staging union fixture. Compatibility audit: **2 physical schema variants, 3 files, 170 rows, non-null/unique record IDs, permissive schema union PASS**; unified event_time timestamp[ns]; optional ingestion_date and batch_id projected correctly.
- Canonical OpenAQ projection passed for all 170 rows and preserved provider AirGradient, owner Walkthru Earth, CC BY 4.0, attribution Walkthru Earth, Africa/Cairo timezone and non-monitor/non-mobile flags.
- Created docs/reports/OPENAQ_SILVER_SCHEMA_UNION_PROBE_2026-12-08.md. This verifies historical-loader vs current Spark foreachBatch-writer physical compatibility. It does not exercise the long-lived Structured Streaming query, Kafka offset ingestion, watermark state across real micro-batches, or existing checkpoint migration. The legacy Silver service remains stopped and no existing checkpoint was touched.
- Updated pre-schema validator wording to reflect the mixed writer/historical evidence while retaining SCHEMA_FREEZE_GO=NO until owner decisions and active checkpointed-stream rollout evidence are complete.


## Later addendum — isolated Structured Streaming Silver probe (2026-12-08)

- Added a safe runtime override for Silver trigger cadence: SILVER_TRIGGER_INTERVAL defaults to the existing production value of 10 minutes; isolated probes can use a short trigger without editing source. Production default is unchanged.
- Added scripts/probe_silver_stream_isolated.py. It enforces dedicated staging/probe roots, uses an isolated checkpoint, suppresses Kafka notifications, and never targets the active Silver or checkpoint paths.
- Ran the actual create_stream Structured Streaming query on Spark 3.5.7 against five staged Bronze Parquet files. The source measurements and source envelopes were real OpenAQ normalized records; the temporary Bronze Kafka partition/offset/timestamp envelope was synthetic. Probe settings used a 2-second trigger and 0-second watermark solely to flush the bounded test window; production defaults remain unchanged.
- Result: **5 input rows, 5 persisted Silver rows, 5 Parquet files, 10 microbatches, 0 invalid/quarantined rows**. The query used a new isolated checkpoint at /opt/project-data/checkpoints_probe_stream_final_20261208 and was stopped gracefully.
- Combined the five Structured Streaming outputs with the 168-row historical Silver batch in a fresh staging union. Compatibility audit: **2 physical schema variants, 6 files, 173 rows**, all record IDs non-null/unique, unified timestamp[ns], optional historical fields handled, SOURCE_SCHEMA_COMPATIBILITY=PASS. Canonical projection passed for all 173 rows and retained provider/owner/license/attribution/timezone/monitor metadata.
- This now exercises the actual Spark Silver readStream file source, watermark/deduplication operator, foreachBatch callback and isolated checkpoint. It does not exercise real Kafka offsets into Bronze, the production 48-hour watermark behavior, production notification publishing, or migration/reuse of the active checkpoint. The long-lived Silver service remains stopped.
- Updated docs/reports/OPENAQ_SILVER_SCHEMA_UNION_PROBE_2026-12-08.md and the pre-schema validator wording. D15 physical compatibility is now PASS across historical and isolated Structured Streaming output; production Kafka/checkpoint cutover remains untested and schema freeze remains NO-GO.


## Gate 0A follow-up — current OpenAQ location/sensor metadata and both license IDs verified (2026-12-08)

- Ran a staging-only live metadata snapshot probe using OpenAQ v3: 4 locations, 12 sensors, 16 deterministic snapshots, 16 unique IDs. All snapshots preserve observed_at_utc and leave source-effective-from/to null rather than inferring them.
- Current location inventory: two AirNow locations (owner/attribution metadata Unknown Governmental Organization) and two AirGradient locations (owner/attribution Walkthru Earth). Location-scoped license IDs: 33 (US Public Domain) on the two AirNow locations and 41 (CC BY 4.0) on the two AirGradient locations.
- Queried both official OpenAQ license endpoints live. ID 33: attributionRequired=false, commercialUseAllowed=true, modificationAllowed=true, redistributionAllowed=true, shareAlikeRequired=false. ID 41: attributionRequired=true, commercialUseAllowed=true, modificationAllowed=true, redistributionAllowed=true, shareAlikeRequired=false. OpenAQ platform attribution remains required under its Terms of Use.
- Updated docs/architecture/dwh/SOURCE_DATA_RIGHTS_REVIEW_2026-12-08.md with both license IDs, current locations/owners/providers and date ranges. This improves source-specific evidence for the current four-location inventory but is not a legal determination and does not grant rights for future locations. CAPMAS 2017 boundary redistribution terms remain unresolved.
- The snapshot JSONL is stored only in Docker staging, not in the canonical Silver/Gold lake, database or repository. No persistent history/retention policy was introduced.


## Gate 0A follow-up — OpenAQ license documentation/API discrepancy captured (2026-12-08)

- Added scripts/probe_openaq_license_metadata.py and captured the raw authenticated API responses for license IDs 33 and 41 to local staging at /opt/project-data/staging/openaq_license_metadata_probe_20261208/licenses.jsonl.
- Live response at 2026-12-08T11:23:15Z: ID 33 US Public Domain has attribution=false, redistribution/modification/commercial=true, share_alike=false. ID 41 CC BY 4.0 has attribution=true, redistribution/modification/commercial=true, share_alike=false.
- Found a documentation inconsistency: the OpenAQ Licenses docs example for ID 41 shows shareAlikeRequired=true, but the live endpoint returns false. The official CC BY 4.0 deed lists attribution and no additional restrictions, not a ShareAlike condition. This aligns with the live response, but the docs example discrepancy is recorded and requires OpenAQ clarification before broad policy reliance.
- Updated the source rights review. Do not treat the license API flags alone as a legal determination; per OpenAQ Terms, provider terms and third-party claims remain the user's responsibility. CAPMAS boundary rights are still unresolved.


## Gate 0A follow-up — source-governorate conflict false-negative fixed (2026-12-08)

- Found a real defect in spark/dwh/openaq_observation.py: the Spark label normalizer used regex [A-Za-z0-9]+, replacing alphanumeric names with underscores instead of replacing separators. Alphabetic labels such as Cairo and Alexandria therefore collapsed to the same token and genuine source-vs-polygon conflicts could be missed.
- Fixed normalization to replace non-alphanumeric separators, trim boundary underscores, and apply one shared canonical alias map for Sharkia/Sharqia and North/South Sinia/Sinai. Null and whitespace-only source labels are treated as missing, not as conflicts.
- Added an eight-case Spark regression probe: Cairo vs Alexandria flags conflict; exact matches, punctuation/spacing variants, approved aliases, null and blank labels behave as expected. Containerized Spark 3.5.7 probe: SOURCE_LABEL_CONFLICT_PROBE=PASS.
- Rebuilt isolated DWH prototype run_20261208_03 from 1,476 Bronze rows: 1,285 accepted, 191 quarantined, 636 hourly fact rows. The corrected logic flags exactly one source-label conflict fact row and one monitoring-location dimension row. The real mismatch is OpenAQ location 352828: original source label Cairo, CAPMAS_ADMIN1_2017 point-in-polygon governorate Alexandria. Original source label is retained; the conformed governorate is Alexandria; conflict flag=true.
- Extended scripts/validate_dwh_prototype.py with three checks for conflict flag/normalized-label consistency, non-null flags, and both labels present. Prototype reconciliation now passes **35/35 checks**; conflict flag mismatches=0 and conflict rows missing labels=0.
- The Windows-host PySpark worker cannot reliably start in this environment; the Spark regression test is marked to run in the containerized Spark runtime on Windows. The container probe and full prototype reconciliation are the passing runtime evidence.
- This closes the technical false-negative in the prototype conflict detector. Owner approval of the conflict policy and CAPMAS boundary rights remain open; the 168-row recent historical Silver batch has null source labels and does not contain a conflict case.


## Final validation and image packaging — 2026-12-08

- Full non-Spark unit suite after the latest fixes: **360 passed, 9 skipped, 26 deselected, 1 warning** (joblib Windows core-count detection warning only).
- Ruff: PASS across all touched Python files. Compileall: PASS. Pre-schema validator: PRE_SCHEMA_ARTIFACTS_VALID=YES; SCHEMA_FREEZE_GO=NO. Docker Compose config: PASS. git diff --check: PASS (only existing line-ending normalization warnings).
- Rebuilt the local image tag egypt-air-quality-spark:local so the corrected governorate-label normalization and Silver trigger override are included in the image for the next controlled container recreation. No running container was recreated or restarted; the existing Spark master/worker containers continue running their prior image instance, and spark-silver remains stopped as before.
- Final Compose status inventory confirms no service was started, stopped, or restarted by these probes/builds. Existing databases, active checkpoints, canonical Bronze/Silver/Gold data and Azure resources were not modified by the isolated Spark probes. No files were deleted and no Git commit/history operation was performed.
