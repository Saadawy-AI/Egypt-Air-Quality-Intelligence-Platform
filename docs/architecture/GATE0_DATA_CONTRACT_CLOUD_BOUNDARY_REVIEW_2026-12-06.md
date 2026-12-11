# Gate 0 — Data Contract & Cloud Boundary Review
Date: 2026-12-06
Project: Egypt Air Quality Intelligence Platform
Status: **IN PROGRESS — contract freeze is not approved**

## 1. Scope and safety
This pass reviewed the current Silver DWH contract package, source-profile and forecast-vintage audits, existing ADLS Gen2 Silver DWH folder structure, and offline contract validators.

No DWH SQL was changed or applied. No existing lake object, database row, Docker volume, checkpoint, or local dataset was modified. No Azure resource was provisioned. The ADLS operation in this pass was a read-only directory listing. No Git history or branch operation was performed.

## 2. Silver DWH contract — current baseline
Authoritative draft:
- `docs/architecture/dwh/contracts/silver_dwh_contracts_v0.2.yaml`
- `docs/architecture/dwh/contracts/source_metric_mapping_v0.1.yaml`
- `docs/architecture/dwh/contracts/governorate_crosswalk_v0.1.yaml`
- `docs/architecture/dwh/contracts/silver_dwh_batch_manifest_v0.1.schema.json`

Current target:
- Root: `silver/dwh/v1/`
- Format: Parquet with explicit canonical schemas.
- Dimensions: 10 candidate conformed dimensions.
- Facts: 6 candidate fact subjects, with physical observations kept separate from provider/model outputs.
- Facts partition by UTC event year/month; dimensions remain unpartitioned.
- Batch identity is deterministic; files are staged and validated first; committed manifest is written last.
- Consumers read only committed manifests.
- Existing Silver landing datasets remain immutable source inputs; the current curated Silver datasets are not yet the dimensional DWH.

The ADLS Gen2 read-only listing confirmed that the expected versioned directories exist under `silver/dwh/v1/`: 10 dimension directories, 6 fact directories, lineage/source_batch_registry, and manifests. This confirms directory scaffolding only; it does not prove that any DWH Parquet batch or committed manifest has been published.

## 3. Validation rerun
Executed with the project Conda interpreter:
- Pre-schema contract validator: all listed artifact checks passed; it explicitly returned `PRE_SCHEMA_ARTIFACTS_VALID=YES` and `SCHEMA_FREEZE_GO=NO`.
- Geography validator: 27/27 crosswalk codes/names matched the current CAPMAS 2017 reference; all three current OpenAQ locations resolved to one polygon.
- Source schema compatibility validator: two physical OpenAQ Parquet schema variants were unified; 20,429 rows read; all record IDs were non-null and unique; no source Parquet files were rewritten.

These results validate the preparation artifacts and current snapshot checks. They do not close the semantic, licensing, provenance, or security blockers below.

## 4. Gold ML & Analytics contract — not yet frozen
Gold remains reserved for ML and analytics products, not the canonical DWH:
- Candidate product families: ML feature datasets, prediction outputs, model evaluation outputs, and dashboard-ready analytical aggregates.
- The legacy `hourly_measurements_v4` Gold aggregate must remain a legacy/current output until a parity-tested replacement is approved. It must not be silently re-labelled as the new Silver DWH.
- Provider forecasts must be distinguished from ML-generated predictions and from historical/model-estimate aggregates.
- Model artifacts and model registry metadata should have an explicit ownership/retention contract; do not treat arbitrary files in Gold as the model registry.
- The current forecasting audit reports that production forecast publishing is not implemented, provider-vintage provenance is incomplete, and forecast output tables are empty. No seven-day production forecast capability should be claimed.

A formal Gold dataset contract is still required before Gold paths or schemas can be frozen. Proposed subject families are `gold/ml/features/`, `gold/ml/predictions/`, `gold/ml/evaluations/`, and `gold/analytics/`; these are proposals only and must not be used for production writes yet.

## 5. Storage boundary proposal
| Storage boundary | Responsibility | Status |
|---|---|---|
| ADLS `bronze` filesystem | Immutable raw source payloads and source-ingestion batches | Existing; preserve current paths |
| ADLS `silver` filesystem | Conformed dimensional DWH under `dwh/v1/` | Folder scaffolding verified; no committed DWH batches confirmed |
| ADLS `gold` filesystem | Versioned ML and analytics products only | Responsibility agreed; formal product contracts still required |
| Separate `checkpoints` filesystem/container | Spark streaming checkpoints and other resumable processing state | Recommended; not provisioned or tested |
| OLTP PostgreSQL server | Operational state and transactions | Keep independent |
| OLAP PostgreSQL server | Analytical serving/query interface | Keep independent; never merge with OLTP |

Checkpoint state must not be placed inside Bronze/Silver/Gold business datasets. A dedicated filesystem/container is preferred to provide independent lifecycle, permissions, and cleanup policies. Do not create it until access and retention requirements are approved.

## 6. Identity and orchestration proposal — pending approval
- Local development: use the developer's Entra ID login for read-only access and controlled local integration tests; do not put account keys, SAS tokens, client secrets, or connection strings in source files.
- Azure-hosted Databricks: use a dedicated Databricks access connector/managed identity with least-privilege RBAC scoped to the required filesystems.
- Azure-hosted Container Apps: separate managed identities for analytics and operations apps; preserve separate OLAP/OLTP permissions.
- Local Airflow: use a dedicated non-interactive identity only after its authentication mechanism, credential storage, rotation, and scope are approved. A developer's interactive CLI session is not a production workload identity.
- Airflow-to-Databricks: prefer a supported Databricks Jobs API operator/provider when its installed version supports the selected OAuth/identity flow; otherwise use a small authenticated API client. In either case Airflow submits and monitors jobs; Spark transformations execute on Databricks.
- Production networking, private endpoints/DNS, firewall policy, and identity scopes remain open.

## 7. Open blockers — no schema freeze yet
1. D1/D5: approve source-label conflict handling and verify boundary vintage, attribution, and redistribution rights.
2. D2: keep UM003 quarantined until its physical meaning and unit are verified.
3. D3/D14: finalize source-scoped location/sensor identity and provider metadata history.
4. D6/D12/D13: preserve Open-Meteo returned grid, provider model/run evidence where exposed, native cadence/interpolation semantics, and AQI fields actually persisted.
5. D7: freeze source-specific timezone fallback and DST behavior.
6. D8: publish deterministic batch-ID canonicalization test vectors.
7. D9: validate monthly volume/file sizing against the proposed partition policy.
8. D10: approve local and Azure workload identities, RBAC, private networking, and public-access posture.
9. D11: reconcile ingestion source registry, Silver source codes, and OLAP `dim_data_source` seeds.
10. D15: implement and test a canonical read-time OpenAQ projection across both existing schemas without rewriting source Parquet.
11. Gold: define each product's grain, schema version, lineage, retention, publication/manifest semantics, and consumer contract.
12. Forecasting: define immutable provider snapshot/vintage semantics and separate provider forecast publication from ML inference.

## 8. Gate 0 decision
**NOT PASSED.** The current Silver contract package is a strong draft and its offline validators pass, but the project is not ready to freeze the DWH schema or publish production Silver/Gold data.

Safe next work:
1. Close or explicitly accept each D1–D15 exception with evidence.
2. Define the Gold product contracts and checkpoint lifecycle.
3. Approve the Entra/managed-identity and network model.
4. Re-run all validators and review the final contract diff.
5. Only then mark Gate 0 approved and proceed to the non-destructive ADLS connectivity spike.

## 9. Explicit non-actions
- No DWH SQL DDL/schema changes or database migrations.
- No production Silver or Gold writes.
- No Azure resource creation, modification, or deployment.
- No checkpoint or source-data movement/deletion.
- No Docker service shutdown/recreation.
- No Git commit, push, reset, checkout, or clean.


## 10. Silver design decisions approved by project owner
The project owner approved the following target Silver DWH policies on 2026-12-06:
- Storage format: Parquet with Snappy compression. CSV may be used for interchange/debug exports, not as the canonical DWH storage format.
- Event timestamps: UTC instants; reporting timezone remains `Africa/Cairo` and is derived for reporting only.
- Fact partitioning: UTC event year/month. Dimensions remain unpartitioned unless measured scale later justifies otherwise.
- Explicit canonical schemas with controlled schema versioning; additive evolution requires a version bump.
- Data-quality and referential-integrity gates must pass before publication.
- Deterministic batch identity and idempotent retry behavior.
- Write data to a staging prefix, validate files/counts/checksums, then publish the committed manifest last. Readers consume committed batches only.

Approval is a design decision, not evidence of implementation or permission for production writes. No SQL schema, source dataset, Azure object, Docker service, or Git history was changed by this approval.

## 11. Read-only implementation conformance check
Re-ran `scripts/verify_dwh_pre_schema_contracts.py`: YAML contracts and sample manifest validate; deterministic batch-ID policy, SHA-256, manifest-last and UTC month partition policy are present in the draft contract. The validator still reports `SCHEMA_FREEZE_GO=NO`.

Inspected `spark/silver/ingestion.py` and the current Airflow platform DAG. Findings:
- Existing streaming Silver writes Parquet, but does not explicitly set Snappy compression in the writer; effective compression therefore remains dependent on Spark defaults/configuration and is not proven by this code inspection.
- Existing streaming Silver partitions by `ingestion_date` inside `batch_id=<Spark batch id>`, not by the approved DWH fact `event_year`/`event_month` layout. This is an existing curated streaming/landing output, not the new dimensional Silver DWH.
- The existing streaming writer uses deterministic Spark micro-batch directory names and overwrite-on-retry, checks `_SUCCESS` and persisted row counts, then emits a Kafka notification. It does not implement the approved SHA-256 canonical-identity batch ID, DWH manifest schema, per-file SHA-256 reconciliation, or manifest-last committed-batch protocol.
- The existing streaming validation covers source/topic matching, timestamp parsing, Egypt coordinate bounds and numeric measurement checks, with invalid rows quarantined. It is not yet the complete DWH quality gate (natural-key/grain uniqueness, dimension resolution, authoritative geography, unit crosswalk, source/model provenance and lineage reconciliation).
- Spark session timezone is explicitly UTC in the existing streaming job. This is a useful aligned behavior, but it does not establish all DWH timestamp/source-timezone semantics.
- No dedicated dimensional DWH build implementation was found in the inspected `spark/jobs` and `spark/silver` paths; the current contract remains a design/pre-schema artifact.

Conformance summary:
| Approved policy | Current evidence | Result |
|---|---|---|
| Parquet + Snappy | Parquet writer present; compression not explicitly pinned/verified | PARTIAL |
| UTC event timestamps | Spark session UTC; source fallback logic exists | PARTIAL |
| UTC year/month fact partitions | Current stream uses ingestion_date; DWH partitioning only in contract | GAP |
| Explicit DWH schemas/versioning | Draft contract and manifest schema; no dimensional DWH writer verified | PARTIAL / GAP |
| DWH quality gates before publication | Existing stream checks are narrower than DWH requirements | GAP |
| Deterministic idempotent DWH batch IDs | Spark micro-batch ID overwrite is present; canonical SHA-256 DWH identity not implemented | GAP |
| Manifest-last publication | Draft policy/schema only; current stream uses `_SUCCESS` and Kafka notification | GAP |

No implementation changes or data writes were performed during this conformance check. Keep the existing streaming pipeline intact until the dimensional DWH replacement is implemented and validated in an isolated versioned target.


## 12. Gold ML & Analytics contract — read-only implementation review
The following target product families are carried forward as the Gate 0.2 working baseline (not yet a production path/schema freeze):
- `gold/ml/features/`: versioned training/inference feature datasets.
- `gold/ml/predictions/`: ML-generated predictions only.
- `gold/ml/evaluations/`: reproducible evaluation outputs and metric summaries.
- `gold/analytics/`: dashboard-ready analytical aggregates and curated metrics.
Provider-issued forecasts are a separate product family from ML predictions and must retain provider snapshot/vintage identity; they must not be collapsed into generic ML outputs.

Read-only code evidence:
- `spark/gold/aggregation.py` currently writes the legacy `gold/hourly_measurements_v4` Parquet aggregate. It uses UTC Spark session timezone and notification-driven deterministic batch paths, but does not explicitly pin Snappy compression, emit a Gold product manifest, or implement the proposed versioned ML feature/prediction/evaluation products.
- The current Gold aggregation flattens Open-Meteo AQI/weather values into generic hourly measurement aggregates. It does not preserve provider issue/model vintage metadata or publish a distinct provider forecast product. This is consistent with the prior provider-vintage audit; do not treat the legacy aggregate as the new Gold contract.
- `airflow/dags/egypt_air_quality_ml.py` schedules weekly PM2.5 candidate training and registers candidate/rejected lifecycle metadata, holdout metrics and artifact checksum/URI in OLAP. It explicitly does not automatically deploy candidates.
- `07_Machine_Learning/Training/train_pm25.py` trains a one-hour-ahead rolling PM2.5 candidate using actual OpenAQ observations and a chronological holdout. It is not qualified evidence for 168-hour recursive or direct multi-horizon production forecasts.
- `07_Machine_Learning/Inference/README.md` confirms production inference adapters are not implemented and candidate models are not approved for production deployment.
- No MLflow tracking/registry integration or Azure Databricks model registry workflow was established by this read-only review. The existing OLAP model tables and local candidate artifacts are not equivalent to MLflow Model Registry.
- Forecasting gap evidence remains: provider requests are currently two days, provider issue/vintage metadata is incomplete, and production forecast publishing/verification tables remain empty. Do not claim seven-day production forecast capability.

Gold contract policy proposed for formal freeze:
1. Canonical storage format Parquet + Snappy; CSV only for exports/interchange/debugging.
2. UTC instants for event, generated, issued/retrieved and valid times; preserve `Africa/Cairo` only as a reporting/calendar interpretation using IANA timezone rules.
3. Explicit schemas and independently versioned product contracts; never silently change product grain or meaning.
4. Every product must declare grain, primary/natural key, schema version, source batch references, transformation/code version, created-at UTC, quality status, retention, owner and consumers.
5. Feature datasets must record feature-set version, point-in-time cutoff, label/target definition, source snapshot and leakage controls.
6. ML predictions must record model name/version, model artifact reference/checksum, prediction run ID, generated-at UTC, valid-at UTC, target metric/unit, geography, horizon, quantile where applicable, and input feature/data versions.
7. Provider forecasts must remain separate and preserve provider, endpoint/request parameters, provider model identity where actually exposed, immutable snapshot ID, retrieved-at UTC, issued-at only when authoritative, valid-at UTC, units, and response checksum. Never substitute retrieval time for provider issue time.
8. Evaluation outputs must record model/version, evaluation dataset/version, temporal window, horizon, geographic/metric scope, sample count, evaluation code version and metrics (including MAE/RMSE/R² where applicable); compare against documented baselines.
9. Publish only after schema, null/duplicate/grain, range/unit, lineage, completeness and checksum gates pass. Stage first and write the committed manifest last; readers consume committed products only.
10. MLflow Model Registry on Azure Databricks is the proposed model lifecycle/artifact registry. OLAP remains the analytical serving and reporting store; OLTP remains operational and separate. Confirm the exact MLflow deployment/permissions/network design in the Azure identity and platform gate.
11. Legacy `hourly_measurements_v4` remains an existing legacy product until a replacement passes row/grain/value parity and consumer migration. Do not rename or repurpose it as the new Gold product family.

Gate 0.2 status: **DRAFTED — NOT FROZEN**. This review is read-only. No Gold path was created, no data was written, no model was registered/deployed, no SQL schema was changed, and no Azure resource or Git history was modified. Existing legacy streaming Gold must remain running until its replacement has been implemented, parity-tested and approved.


## 13. D7 source-timezone evidence update (2026-12-07)

A follow-up code review established:
- Open-Meteo Air Quality and Weather clients both request `timezone=UTC`.
- The shared normalizer converts offset-aware timestamps to UTC and interprets naive Open-Meteo timestamps as UTC under that request contract.
- The response metadata (`timezone`, `utc_offset_seconds`) is not yet validated. A malformed, ignored, or changed API response could therefore be misinterpreted as UTC. Add strict source-response metadata validation and fixtures for GMT/UTC, non-zero offset, and missing metadata.
- OpenAQ event time is taken from the API's `datetime.utc`; `datetime.local` is retained only as metadata. Missing UTC is not currently replaced with local wall time. Keep such records quarantined/rejected unless an authoritative source-specific conversion policy is approved.
- Do not use a fixed Egypt UTC offset. Any reporting conversion must use the `Africa/Cairo` IANA timezone database and cover historical/future DST behavior relevant to the data period.

D7 remains **OPEN** until the response validation, OpenAQ missing-UTC policy, and DST test evidence are completed and reviewed. No source data was modified.


## 14. D7 enforcement progress (2026-12-07)

Implemented fail-closed source-time validation:
- Open-Meteo clients require response `timezone` to be `UTC` or `GMT`, `utc_offset_seconds` to be numeric zero, and `hourly.time` to be an array. Both clients still request `timezone=UTC`.
- OpenAQ normalization requires `datetime.utc`, requires an explicit zero UTC offset, and canonicalizes to UTC `Z`. `datetime.local` is metadata only and is never used as a fallback.
- Regression tests cover absent/invalid/non-zero timezone metadata and OpenAQ missing/naive/non-zero-offset timestamps.

Focused/full non-Spark validation at this point: 205 passed, 6 deselected, 4 warnings, 3 subtests passed. Ruff and compileall passed for changed ingestion modules.

D7 remains OPEN pending `Africa/Cairo` IANA-zone reporting/DST conversion tests and confirmation of the exact live Open-Meteo response metadata shape. No fixed offset is allowed. Do not freeze schemas or publish production data on this basis alone.


## 15. D7 Cairo reporting-zone tests (2026-12-07)

Implemented `to_reporting_timezone()` using Python IANA `ZoneInfo`, requiring explicit-offset event instants and preserving UTC as canonical storage. Added tests for Africa/Cairo winter UTC+02, summer UTC+03, and the 2026 spring-forward/fall-back transition boundaries. Added direct OpenAQ normalizer tests rejecting missing, naive, or non-zero-offset `datetime.utc` and preserving local time only as metadata.

Latest full non-Spark suite: 221 passed, 6 deselected, 4 warnings, 3 subtests passed; repository-wide Ruff, compileall, and git diff check passed. D7 remains OPEN pending controlled live Open-Meteo response metadata verification and operational quarantine/fallback review. No live ingestion or production write was performed.


## 16. D8 deterministic batch identity test vector (2026-12-07)

Added a contract-only canonical identity helper at `ingestion/utils/batch_identity.py`, implementing the six approved identity fields, UTF-8 canonical JSON with sorted object keys/compact separators, canonical sorting of source references, SHA-256, and `b1-<first 24 hex>` output. Published fixed vector at `docs/architecture/dwh/contracts/batch_identity_test_vectors_v0.1.json`:
- SHA-256: `8ae55d4ac48348fcaea93600f7528ccf530c28dfecaff0c578358699ec308ae9`
- Batch ID: `b1-8ae55d4ac48348fcaea93600`

Tests verify exact canonical JSON/hash parity, input order invariance, identity-field sensitivity, and invalid-input rejection. The helper is not wired into the current streaming writer. D8 algorithm evidence is implemented; pending project-owner review of the vector/contract before calling the decision formally closed. No production batch publication or schema freeze is authorized.


## 17. D11 source registry alignment progress (2026-12-07)

The ingestion source registry is now explicit and immutable, with exactly three supported external API sources and their source types/datasets/topics/adapters. `SUPPORTED_SOURCES` in the record schema derives from it. The Silver DWH contract, source-metric mapping, and fresh OLAP `dim_data_source` seed now contain the same three codes and source types. ESP32/IoT was removed from these target artifacts in accordance with the project's cancellation of IoT/Wokwi; no existing database rows were deleted or changed.

Static regression tests verify exact code/type parity across registry, Silver contract, and OLAP seed, and confirm adapter modules exist. Four tests pass. The pre-schema contract validator passes and still reports `SCHEMA_FREEZE_GO=NO`.

D11 remains OPEN pending a read-only inspection of the already-running local OLAP `dim_data_source` rows. No database writes were performed.


## Local readiness follow-up — 2026-12-07

- **D7 live response metadata:** A read-only controlled GET was performed against both Open-Meteo Air Quality and Weather APIs using `timezone=UTC`. Both returned `utc_offset_seconds=0`, timezone label `GMT`, and 48 hourly timestamps. The existing timezone unit tests cover Cairo winter/summer offsets and DST transitions. This closes the live API metadata check only; source-specific fallback policy remains subject to contract review.
- **D11 live source registry:** A read-only query of `egypt_air_warehouse.core.dim_data_source` matched exactly the three approved active sources and types: OpenAQ=`ground_observation`; Open-Meteo Air Quality and Weather=`model_output`. No rows were changed. D11 source-code/type reconciliation is closed for the current live OLAP database.
- **Spark validation:** Built the isolated Spark 3.5.7 test image and executed the Spark-marked suite in a network-disabled, read-only container. Result: **6 passed**. Pytest emitted only runner-environment warnings for the unregistered marker and disabled cache writes; no test failures.
- **Fresh OLTP/OLAP preparation:** Added `docker-compose.fresh-databases.yml`, a clean-room bootstrap definition with new independent named volumes (`eaqi_oltp_fresh_data`, `eaqi_olap_fresh_data`), separate internal networks, no host-published PostgreSQL ports, and only the two database services. Compose configuration validation passed. The fresh services have **not** been started; the existing databases and volumes remain untouched.
- **Regression validation:** Non-Spark suite **242 passed, 6 deselected**; repository Ruff passed; compileall passed; live database separation verifier passed (11 OLTP tables, 37 OLAP table relations, 15 analytics views); pre-schema validator passed with `SCHEMA_FREEZE_GO=NO`; Compose validation and `git diff --check` passed.

### Still open
D1/D5 source attribution, boundary vintage and licensing approvals; D2 UM003 semantics/unit; D3/D14 source-scoped station/sensor identity and metadata history; D6/D12/D13 provider model/grid/cadence/interpolation/AQI provenance; D8 owner approval of canonical batch identity; D9 partition/file sizing evidence; D10 Azure workload identity/RBAC/private-network approval; D15 canonical OpenAQ read-time projection; Gold product contracts; provider-vintage and ML forecast publishing. No production schema freeze is authorized.


## Gate closure evidence update — 2026-12-07 (read-only data profiling and canonical reader)

### Closed technical checks
- **D2 containment:** UM003 remains explicitly unmapped and quarantined in the source metric contract. No PM mass-concentration mapping is allowed. The metric remains unavailable to conformed analytics until provider semantics are documented; the platform is protected from accidental misuse.
- **D7 live API UTC check:** Both Open-Meteo endpoints returned `utc_offset_seconds=0` and 48 hourly timestamps for a controlled UTC request. Cairo reporting conversion/DST unit tests remain green. This closes the observed response-metadata check; fallback-policy approval remains a separate design item.
- **D9 partition/file sizing:** Added `scripts/profile_dwh_partition_sizing.py` and profiled the current active Silver snapshot read-only:
  - OpenAQ: 173 files, 20,429 rows, 2.039 MiB compressed; historical rows span multiple months.
  - Open-Meteo AQ: 712 files, 7,129 rows, 4.970 MiB compressed; current snapshot is in 2026-11.
  - Open-Meteo Weather: 760 files, 7,128 rows, 5.150 MiB compressed; current snapshot is in 2026-11.
  - The current files are micro-batch/small-file artifacts, not an appropriate DWH target layout. For this low-volume baseline, publish one compacted file per dataset/UTC month (dimensions unpartitioned); retain 128–512 MiB as a scale target only when monthly data volume justifies it. Do not split by governorate/metric/source. Re-profile when volume materially grows.
- **D11 live source registry:** Read-only OLAP query matched exactly the three approved active source codes/types; no SQL writes.
- **D15 canonical OpenAQ projection:** Added `ingestion/utils/openaq_silver_reader.py` as a read-time-only consumer projection. It permissively unions streaming/historical Parquet schema variants, explicitly projects typed columns, preserves source labels/coordinates and optional lineage fields, normalizes event instants to UTC, and rejects null/duplicate record IDs. Three unit tests pass. A read-only run against the actual 173-file snapshot returned **20,429 rows / 20,429 unique IDs**, source code `openaq`, with no source Parquet rewrites.
- **Spark:** Isolated Spark 3.5.7 suite passed **6/6**.
- **Python:** Non-Spark suite remains **242 passed, 6 deselected** (the new projection's 3 focused tests pass separately and are included in the current test source; refresh the full-suite count on the next validation pass).

### Still not closable without further evidence or owner/provider decisions
- **D1/D5:** Point-in-polygon/source-label conflict policy is documented and raw labels/coordinates are preserved, but boundary vintage and redistribution/license terms are not approved. Do not publish externally or freeze the geography contract.
- **D3/D14:** The sanitized OpenAQ metadata snapshot exists, but ingestion still needs durable provider/owner/license/timezone/monitor metadata capture and effective-dated history in the DWH.
- **D6/D12/D13:** Open-Meteo model/grid/run provenance and cadence semantics are not fully retained; observed API response has no model field. AQI request/response fields need a versioned mapping and end-to-end persistence validation.
- **D8:** Deterministic identity implementation and fixed vector exist; owner sign-off on the exact canonicalization contract is pending.
- **D10:** Azure identity/RBAC/private-network posture needs explicit owner approval and a real, authorized federation setup.
- **Gold and forecasting:** Product grains, schemas, lineage, retention, provider vintage and ML prediction/evaluation contracts remain draft.
- Fresh OLTP/OLAP Compose remains prepared but not started; no new database bootstrap or application cutover was performed.

`SCHEMA_FREEZE_GO=NO` remains mandatory.


### Final regression pass after D15 reader and D9 profile
- Full non-Spark suite: **245 passed, 6 deselected, 4 warnings, 3 subtests passed**.
- Repository-wide Ruff: PASS.
- Compileall for ingestion, ingestion tests and scripts: PASS.
- Fresh-database Compose and Spark-test Compose configuration validation: PASS.
- `git diff --check`: PASS; only existing/expected line-ending conversion warnings were emitted.
- Spark suite remains **6 passed** from the isolated Spark 3.5.7 run.

## 11. D3/D14 and D6/D12/D13 — provenance capture implementation pass (2026-12-07)

### OpenAQ source-scoped metadata capture — implemented; history contract still open
The ingestion normalizer now carries location ID/name/locality/timezone, monitor/mobile flags, provider, owner, license/attribution payloads, sensor ID/name, parameter ID/display name/unit, and the sensor last-known datetime payload. Nested metadata is JSON-serialized to preserve it in the existing string-valued metadata map.

A controlled read-only OpenAQ API check for location 352828 confirmed the live location detail response exposes timezone, monitor/mobile flags, provider, owner, and license/attribution fields. The sensor response exposes sensor identity, parameter metadata, and a structured datetimeLast value. No measurement ingestion or Kafka publishing was performed.

Remaining D3/D14 gap: there is no separate effective-dated provider/location/sensor metadata history table or immutable metadata snapshot registry. The normalized record carries the metadata observed at ingestion time, but this is not a full valid-from/valid-to history model. Completeness of every field in the /locations list response across all locations also remains to be profiled. D3/D14 are partially implemented, not closed.

### Open-Meteo grid, request, cadence, units, and AQI provenance — implemented and live-verified
Both Open-Meteo normalizers now preserve returned grid latitude/longitude/elevation separately from requested coordinates; request domain and forecast-days; provider timezone/abbreviation, UTC offset and generation time; model field if returned; hourly_units and returned hourly field inventory; and the all distinct intervals across adjacent returned timestamps.

The pipeline explicitly records interpolation_semantics=not_exposed_in_observed_response. It does not infer native cadence or interpolation behavior from an hourly response.

Controlled live GET checks on 2026-12-07 (Cairo request; no Kafka publishing or lake/database writes):
- Air Quality: 48 hourly rows; returned grid center 30.0, 31.199997; elevation 22 m; UTC/GMT offset 0; observed returned step 3600 seconds; cams_global request; model field absent; all requested us_aqi* fields were returned and present in normalized records.
- Weather: 48 hourly rows; returned grid center 30.02866, 31.219194; elevation 22 m; UTC/GMT offset 0; observed returned step 3600 seconds; model field absent.
- Neither API response exposed an authoritative model/run identity or interpolation semantics. Those values remain unknown and are deliberately not fabricated.

Remaining D6/D12/D13 gap: the captured evidence does not resolve the provider-documentation vs returned-hourly-cadence question (including the CAMS global 3-hour documentation concern), nor establish a stable model/run identifier where the API does not expose one. D6/D12/D13 are partially implemented; provider/semantic confirmation remains open.

### Targeted tests
- New provenance tests cover OpenAQ provider/owner/license/monitor metadata and Open-Meteo grid/units/request/cadence/AQI metadata.
- Targeted ingestion/time/client tests: 27 passed.
- Full non-Spark suite: 247 passed, 6 Spark tests deselected.
- A direct host-Windows Spark run failed in the existing Spark worker process with Python worker exited unexpectedly / WinError 10038. This is an environment/runtime failure, not a passing Spark validation. The isolated Linux/Docker Spark runner was rerun after this provenance change and passed 6 tests (3 non-blocking warnings).

### Gate impact
- D3/D14: partial progress only; not closed.
- D6/D12/D13: partial progress only; not closed.
- No DWH schema freeze, production Silver/Gold write, database bootstrap, Azure write, or source-data rewrite was performed.
- SCHEMA_FREEZE_GO=NO remains unchanged.

## 12. OpenAQ metadata history contract and deterministic snapshot builder (2026-12-07)

Added a draft source metadata history contract:
- `docs/architecture/dwh/contracts/openaq_metadata_history_contract_v0.1.yaml`
- `docs/architecture/dwh/contracts/openaq_metadata_snapshot_v0.1.schema.json`

Added the isolated builder:
- `ingestion/utils/source_metadata_snapshot.py`
- `testing/unit/ingestion/test_source_metadata_snapshot.py`

The builder emits one source-scoped location snapshot and one snapshot per location-scoped sensor. Natural keys are `openaq:location:<location_id>` and `openaq:location:<location_id>:sensor:<sensor_id>`. The canonical content fingerprint uses SHA-256 over source, entity type, natural key, and canonical attributes. Observation time is deliberately excluded from the content fingerprint, so an unchanged metadata version retains its snapshot_id across repeated observations while observed_at_utc remains distinct.

Crucially, source_effective_from_utc and source_effective_to_utc remain null unless OpenAQ provides authoritative effective-time evidence. observed_at_utc is not substituted for source validity time. Location provider/owner/license/attribution, timezone, monitor/mobile status and coordinates are preserved; sensor parameter and first/last-seen/coverage metadata are preserved when supplied.

Validation:
- Snapshot builder focused tests: 11 passed.
- Combined provenance and snapshot tests: 12 passed.
- YAML contract and JSON Schema parse: PASS.
- Ruff on changed implementation and tests: PASS.
- Full non-Spark suite: 257 passed, 6 deselected. Repository-wide Ruff: PASS. Isolated Docker Spark suite rerun: 6 passed (3 non-blocking pytest/cache warnings). JSON Schema and YAML contract parsing: PASS. git diff --check: PASS (line-ending conversion warnings only).

Scope boundary:
- This is a contract and deterministic builder only. It is not wired into the current OpenAQ measurement Kafka topic, and no publisher, dedicated topic, persistent history store, retention policy or Airflow orchestration has been implemented.
- Do not mix metadata snapshots into measurement events or Silver fact tables.
- No production writes, database bootstrap, source Parquet rewrite, Azure operation, backup, or Git operation was performed.

D3/D14 remain PARTIALLY IMPLEMENTED, not closed. Closure requires owner approval of the metadata history contract, an approved separate destination and retention policy, integration tests for a dedicated publisher/store, and proof that source-scoped identity and observation-time semantics are retained end to end.

### Live OpenAQ snapshot-builder smoke check (read-only, 2026-12-07)
- Fetched location details and sensors for location 352828 using the existing authenticated client; one sensor was returned.
- Built two in-memory metadata snapshots (one location, one location-scoped sensor) using the new builder. No Kafka publication or persistence occurred.
- The first /locations?iso=EG page returned four records in this response. The record for location 352828 included provider, owner, licenses, timezone, isMonitor and isMobile fields in the list response itself. This confirms those fields are available on the current list payload for this sampled location; it is not a statistical completeness guarantee for every location/page.
- The separate /locations/352828 details response and /locations/352828/sensors response were also consumed successfully by the builder.

## 39. Gate 0 closure register and split-gate disposition (2026-12-08)

Created the decision-ready register at:
- docs/architecture/GATE0_CLOSURE_DECISION_REGISTER_2026-12-08.md
- docs/architecture/dwh/contracts/open_meteo_provider_provenance_contract_v0.1.yaml

The register separates:
- Gate 0A: restricted internal DWH data-contract freeze.
- Gate 0B: Azure/cloud production go-live.

It records technical dispositions for D1–D15, explicit source eligibility/exclusions, conservative rights handling, Gold product boundaries, Azure production controls, and an owner approval checklist. It does not fabricate owner/legal/cloud approvals.

Current disposition:
- Gate 0A: READY FOR OWNER REVIEW, NOT APPROVED.
- Gate 0B: BLOCKED.
- Production DWH writes and registry integration remain blocked.

### Current runtime update (2026-12-09)
The old standalone fresh-databases Compose file has been retired into archive/compose_legacy/. Its isolated OLTP instance is now an opt-in postgres-oltp-fresh service profile in the canonical docker-compose.yml, grouped under the egypt-air-quality Compose project. Its existing eaqi_oltp_fresh_data volume and eaqi_oltp_fresh_private network are external and preserved. This update supersedes the historical statement above that the fresh database had not been started.
