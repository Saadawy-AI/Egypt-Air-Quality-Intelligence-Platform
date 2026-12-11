# EAQI Multi-Source Phase 2 — Source QA and Canonical Adapter Gates

- Generated: 2026-12-10T12:18:52.876618+00:00
- Decision: **source adapters and structural checks executed; training remains blocked**.

## OpenAQ PM2.5 station QA

- Input rows: 20,116; sensors: 3.
- Record-level structural QA pass: 13,656.
- Known coordinate-conflict rows excluded: 6,367.
- The two other sensor profiles remain manual-review candidates only; no sensor is approved for supervised training.
- No station is representative of Egypt nationally; PM10 ground labels remain absent.

|   station_id |   rows |   unique_timestamps | start_utc            | end_utc              |   max_gap_hours |   median_gap_hours |   observed_hourly_grid_coverage |   canonical_rows |   record_qa_pass_rows | known_spatial_conflict   | candidate_for_manual_review   |   training_eligible_rows | decision                                          |
|-------------:|-------:|--------------------:|:---------------------|:---------------------|----------------:|-------------------:|--------------------------------:|-----------------:|----------------------:|:-------------------------|:------------------------------|-------------------------:|:--------------------------------------------------|
|     17538372 |   1894 |                1883 | 2026-09-07T17:00:00Z | 2026-11-27T06:00:00Z |              16 |                  1 |                         0.97363 |             1872 |                  1802 | False                    | True                          |                        0 | MANUAL_SENSOR_QA_AND_DATA_OWNER_APPROVAL_REQUIRED |
|      2003558 |   6367 |                6367 | 2022-06-20T19:00:00Z | 2023-09-25T15:00:00Z |            2898 |                  1 |                         0.57438 |             6367 |                     0 | True                     | False                         |                        0 | EXCLUDE_KNOWN_COORDINATE_AXIS_CONFLICT            |
|      7041505 |  11855 |               11855 | 2023-09-25T12:00:00Z | 2025-03-04T12:00:00Z |             299 |                  1 |                         0.93901 |            11855 |                 11854 | False                    | True                          |                        0 | MANUAL_SENSOR_QA_AND_DATA_OWNER_APPROVAL_REQUIRED |

## CAMS Global Forecast reference cohort

- Combined reference panel: 3,328 rows; 32 issue cycles; 26 governorates.
- Leads: [24, 48]; pollutants: ['PM10', 'PM25'].
- Response-bound model run IDs: 0; retrieval timestamps: 0; availability timestamps: 0.
- Both source cohorts remain separately identified in every row. The combined panel is for forecast-emulation research only, not station truth.

## Canonical contract adapter test

- OpenAQ sample: 100 rows; valid 0; invalid 100.
- CAMS forecast sample: 100 rows; valid 0; invalid 100.
- Contract errors are retained in JSON; missing retrieval lineage is not fabricated.

## Release gates

- OpenAQ: blocked until sensor metadata, coordinate provenance, averaging-period QA, retrieval lineage and data-owner approval are complete.
- CAMS Global Forecast: blocked for operational predictor use until exact response-bound run ID, retrieval/availability time and model-vintage lineage are captured.
- Open-Meteo: blocked until raw response archives preserve units, endpoint/request, provider run metadata bound to that exact response, and provider availability timestamp.
- EAC4: retrospective research track only; no point-in-time operational use.
- No training, tuning, deployment, cloud compute, registry write, Git commit or push.

## Phase 3 — Open-Meteo response-level metadata capture (local code only)

- Added ingestion/utils/http_response_metadata.py to capture request start, exact HTTP response receive time, HTTP status, response URL origin/path without query parameters, and an allowlist of non-sensitive response headers.
- Updated Air Quality and Weather clients to attach this exact-response HTTP metadata to each fetched source record.
- Air Quality continues to capture the separate CAMS Global metadata endpoint result, but its binding status remains explicitly latest_model_metadata_not_bound_to_individual_response.
- Weather records now explicitly carry a provider metadata status of not_provided_by_weather_client; no run ID or initialization is inferred.
- Updated Open-Meteo normalization pipeline to propagate both HTTP response metadata and observed provider model metadata into normalized record metadata and Kafka-bound records.
- Upgraded immutable forecast snapshot schema to 1.1. It now preserves response metadata, sets prediction_origin_utc to actual retrieval time, records PIT block reasons, and only marks PIT eligible when exact HTTP response metadata and provider run metadata are both bound to that response, run ID exists, and provider initialization/availability are no later than retrieval.
- The separate latest CAMS metadata endpoint remains unbound, so existing Open-Meteo Air Quality records continue to be PIT-blocked. Exact HTTP response capture alone does not establish the provider model vintage.
- Tests cover allowlisted headers, query stripping, both clients, Kafka metadata propagation, snapshot schema, bound/unbound provider metadata and future-availability rejection.
- Focused Open-Meteo/archive tests: 26 passed.
- Full unit suite after all Phase 3 changes: 474 passed, 13 skipped, 1 non-blocking Joblib Windows physical-core warning.
- Ruff, compileall and git diff --check passed for all changed Phase 3 files.
- No live Open-Meteo API call was made; no credentials were used; no Databricks/Azure jobs, paid compute, production deployment, registry/ML Gold, Git commit or push occurred.

## Phase 4 — Multi-source PIT readiness audit (2026-12-10)

- Audited all 19 registered panels across 10 source families; no panel was missing from the registry.
- Registry panel row counts total 6,588,031, but this is explicitly non-additive: panels overlap in grain, source records, and derived representations.
- Operational PIT-ready rows: **0**.
- CAMS EAC4 panels remain retrospective reanalysis; CAMS Analysis remains a diagnostic analysis product.
- CAMS Global Forecast cohorts have no retained retrieval timestamp, provider availability timestamp, or response-bound model run ID in the registered panel.
- OpenAQ PM2.5 station panel has no source retrieval timestamp and no verified availability; sensor/coordinate QA and data-owner approval remain open. Station points cannot be treated as national governorate-area labels.
- Open-Meteo panels have ingestion retrieval timestamps, but their availability field is not provider-verified, availability_verified is false, and response-bound provider run IDs are absent. The audit distinguishes a populated timestamp field from verified provider availability.
- CAPMAS geography, station weather, derived OpenAQ features, and cross-source diagnostics are explicitly classified as join metadata or diagnostic assets, not independent pollution labels.
- No cross-source join, label substitution, training, tuning, or model selection was performed.
- Artifacts:
  - scripts/audit_multisource_pit_readiness.py
  - testing/unit/ml/test_multisource_pit_readiness.py
  - data/processed/ml_multisource_v4/pit_readiness_audit/pit_readiness_summary.json
  - data/processed/ml_multisource_v4/pit_readiness_audit/panel_pit_readiness.csv
  - data/processed/ml_multisource_v4/pit_readiness_audit/pit_readiness_artifact_manifest.json
  - docs/reports/ML_MULTI_SOURCE_PIT_READINESS_AUDIT_2026-12-10.md
- Phase 4 focused tests: 4 passed.
- Full unit suite: 478 passed, 13 skipped, one non-blocking Joblib Windows physical-core warning.
- Ruff, compileall and git diff --check passed for Phase 4.
- No Databricks/Azure action, paid compute, deployment, registry/ML Gold, Git commit or push.

## Phase 5 — Fail-closed forecast-origin as-of join implementation (2026-12-10)

- Implemented `ml/evaluation/multisource_asof_join.py`.
- `qualify_asof_predictors` rejects predictors unless semantic role, source availability, origin/valid time, response-bound model run, initialization/lead consistency, finite value, unit, quality status and governorate-aggregate spatial support pass.
- `build_asof_feature_join` joins long-form features to targets only on exact governorate, prediction origin and target-valid time. It rejects duplicate source-feature grains and never interpolates, backfills, or substitutes source families.
- Reanalysis and analysis products are not allowed as operational predictors; station-point measurements cannot be silently joined into governorate aggregates.
- Added 8 tests for valid joins, availability-after-origin leakage, unverified availability, missing run identity, reanalysis rejection, future initialization, lead mismatch, spatial-support mismatch, duplicate grain and issue-time isolation.
- Phase 5 tests: 8 passed.
- Full unit suite after Phase 5: **486 passed, 13 skipped**, one non-blocking Joblib Windows physical-core detection warning.
- Ruff, compileall and git diff --check passed.
- The implementation is a local contract/helper and is not wired into production or any model-training entrypoint. No current source family has been promoted; PIT-ready row count remains zero.
- No training/tuning, Databricks/Azure action, paid compute, deployment, registry/ML Gold, Git commit or push.

## Phase 6 — Canonical source adapters and staging (2026-12-10)

- Implemented `scripts/build_multisource_canonical_adapters.py` and `testing/unit/ml/test_multisource_canonical_adapters.py`.
- Canonical adapters emitted **1,026,359 rows** from five panels: EAC4 reanalysis targets (117,990), EAC4 reanalysis weather (884,925), two CAMS Global Forecast cohorts (1,664 each), and OpenAQ PM2.5 station observations (20,116).
- Eight additional panels were audited in metadata-only mode: EAC4 model-level-60 trace gases, EAC4 3-hourly fused matrix, CAMS Global Analysis, Open-Meteo AQ, Open-Meteo Weather, OpenAQ station weather, OpenAQ derived horizon features, and CAPMAS geography.
- Open-Meteo: 1,258,572 AQ rows and 974,010 Weather rows; retrieval timestamps exist for all, but verified provider availability = 0, response-bound model run IDs = 0, usable units = 0, and source artifact SHA fields = 0. The 1,256,307/971,580 populated availability fields are not treated as verified provider publication times.
- EAC4 target/weather panels have no retained retrieval timestamps (117,990 and 884,925 rows respectively). They remain retrospective research records.
- CAMS Forecast cohorts have no retrieval timestamp, verified availability, or response-bound model run ID (1,664 rows in each cohort).
- OpenAQ station panel has no retrieval timestamp; averaging period is mapped from its source interval, but sensor QA and station approval remain unresolved.
- The adapter preserves `source_artifact_sha256` separately; it does **not** assume that field is a raw-byte checksum. Canonical `lineage.raw_sha256` remains null unless a distinct explicit raw hash exists.
- All **1,026,359 canonical records** are marked `BLOCKED_MISSING_REQUIRED_SOURCE_EVIDENCE`. This is intentional fail-closed behavior, not a successful operational qualification.
- Output: `data/processed/ml_multisource_v4/canonical_adapter_staging/canonical_source_vintage_records.parquet` (1,026,359 rows; 44 row groups; 13,623,855 bytes).
- Audit: `data/processed/ml_multisource_v4/canonical_adapter_staging/canonical_adapter_audit.json`.
- Artifact hashes: `data/processed/ml_multisource_v4/canonical_adapter_staging/canonical_adapter_artifact_manifest.json`.
- Report: `docs/reports/ML_MULTI_SOURCE_CANONICAL_ADAPTER_AUDIT_2026-12-10.md`.
- New adapter tests: 4 passed. Combined focused PIT/as-of/adapter tests: 16 passed.
- Final full unit suite: **490 passed, 13 skipped**, one non-blocking Joblib Windows physical-core warning.
- Ruff, compileall, git diff --check, and streamed Parquet row/status verification passed.
- A temporary uncompressed JSONL intermediate (1.2 GB) was discarded after the compact Parquet output was verified; only the 13.6 MB Parquet staging output and audit artifacts remain.
- No model training/tuning, Databricks/Azure action, paid compute, deployment, model registry, ML Gold, Git commit or push occurred.

### Current gate
No operational training dataset can be assembled from these panels yet. The next data-engineering task is to fix source lineage at ingestion: persist exact HTTP response metadata, provider-issued model/run identity, trustworthy availability time, raw response checksum, and explicit units. For OpenAQ, persist source retrieval time and sensor metadata/averaging-period QA. After ingestion fixes, rebuild the source panels and rerun the same fail-closed contract; do not reuse current blocked rows as PIT-qualified data.

## Phase 7 — Open-Meteo exact-response lineage capture (2026-12-10)

- Extended `ingestion/utils/http_response_metadata.py` to capture SHA-256 and byte length from the exact HTTP response body bytes, in addition to response-bound status/timing/URL and allowlisted headers. Query strings and sensitive headers remain excluded.
- Added `ingestion/utils/provider_vintage_metadata.py` to normalize Open-Meteo response-vintage evidence. It separates provider retrieval time from local ingestion-observed time and only marks availability verified when:
  - HTTP metadata is bound to the exact response;
  - provider metadata is explicitly bound to that same response;
  - a provider run ID exists;
  - run initialization and provider availability are both no later than response retrieval.
- Latest-model metadata from the separate Open-Meteo metadata endpoint remains explicitly unbound and cannot supply an operational run ID or verified availability.
- The Open-Meteo pipeline already propagates the complete `http_response_metadata` and provider metadata-observed object into normalized event metadata; the new raw body hash and byte count therefore flow with future Kafka/Bronze events without changing the event envelope's canonical JSON response hash.
- Updated forecast vintage archive schema to **1.2**. Snapshots now preserve `raw_response_body_sha256` and byte count; the exact raw-body hash participates in snapshot identity and is required for PIT eligibility.
- Added tests for raw response hashing, metadata propagation, unbound latest-run rejection, provider availability after retrieval, and missing raw-response-hash rejection.

## Phase 8 — Versioned v5 Bronze panel refresh and re-audit (2026-12-10)

- Backed up the original v4 processed-panel directory (136.18 MB) to:
  `D:\Projects\EAQI_LOCAL_BACKUP_20261210\ml_multisource_v4_pre_lineage_rebuild_20261210`.
- Built `data/processed/ml_multisource_v5` as a versioned refresh: all non-Bronze panels copied unchanged from v4; three Bronze event panels were rebuilt with bounded 5,000-record Arrow batches to avoid the earlier full-frame memory allocation failure.
- Updated panels:
  - Open-Meteo Air Quality: 1,258,572 rows.
  - Open-Meteo Weather: 974,010 rows.
  - OpenAQ Bronze measurements: 1,015 rows.
- The refresh correctly refuses to treat ingestion time as provider availability. Current historical Bronze records still show:
  - Open-Meteo AQ/Weather: retrieval timestamps 0, verified availability 0, response-bound model run IDs 0, raw response hashes 0, usable units 0, exact HTTP binding rows 0.
  - OpenAQ Bronze: retrieval timestamps 0, verified availability 0, raw response hashes 0; units present on 1,015 rows.
- This is an evidence limitation in existing Bronze payloads, not a failed transformation. No new API request or ingestion job was run. Future ingestion calls will begin capturing exact response-body hashes; provider availability/run identity will remain blocked until the provider supplies response-bound metadata.
- 22 unreadable Bronze Parquet files were retained as explicit read warnings (18 AQ, 2 Weather, 2 OpenAQ); no source files were deleted or repaired.
- v5 registry contains **19 panels**. The canonical adapter audit covered all 19 (5 canonical adapters + 14 metadata-only panels); 1,026,359 canonical rows remain blocked due missing required source evidence.
- v5 PIT audit: **19 panels audited, 0 missing registry panels, 0 PIT-ready rows**.
- v5 outputs:
  - `data/processed/ml_multisource_v5/panel_manifest.json`
  - `data/processed/ml_multisource_v5/canonical_adapter_staging/canonical_source_vintage_records.parquet`
  - `data/processed/ml_multisource_v5/canonical_adapter_staging/canonical_adapter_audit.json`
  - `data/processed/ml_multisource_v5/canonical_adapter_staging/canonical_adapter_artifact_manifest.json`
  - `data/processed/ml_multisource_v5/pit_readiness_audit/pit_readiness_summary.json`
  - `docs/reports/ML_MULTI_SOURCE_PANEL_BUILD_V5_2026-12-10.md`
  - `docs/reports/ML_MULTI_SOURCE_CANONICAL_ADAPTER_AUDIT_V5_2026-12-10.md`
  - `docs/reports/ML_MULTI_SOURCE_PIT_READINESS_AUDIT_V5_2026-12-10.md`
- Canonical adapter Parquet: 1,026,359 rows, 44 row groups, 13,623,855 bytes; every row remains `BLOCKED_MISSING_REQUIRED_SOURCE_EVIDENCE`. Artifact SHA-256s and source panel registry SHA binding were verified.
- Final full unit suite after these changes: **495 passed, 13 skipped**, one non-blocking Joblib Windows physical-core warning. Ruff, compileall, git diff --check, and v5 artifact verification passed.
- No model training/tuning, API ingestion, Databricks/Azure action, paid compute, deployment, registry/ML Gold, Git commit or push occurred.

### Current gate and next implementation
The v5 panels are now semantically safer and the capture path is ready for future responses, but existing Bronze payloads do not contain the response metadata needed to qualify historical Open-Meteo rows. Next, wire the same retrieval/response lineage into the OpenAQ API fetch boundary and ensure the next approved ingestion run persists these fields to Bronze. Then rebuild v6 and rerun the 19-panel gates. Do not infer historical retrieval times or provider availability from Kafka ingestion timestamps.

## Phase 9 — OpenAQ page-level source lineage hardening and v6 baseline build (2026-12-10)

- OpenAQ ingestion now requires page-level HTTP evidence to cover every returned location, sensor and measurement record exactly once. Invalid, missing, overlapping or timezone-naive response descriptors fail closed before normalization.
- Each normalized station event carries the exact measurement response, the page that supplied its sensor metadata, and the page that supplied its location metadata. This is page-to-record lineage rather than a single hash for a combined multi-endpoint snapshot.
- The OpenAQ vintage extractor requires all three response hashes before reporting complete lineage, but it always leaves provider publication/availability unverified.
- Built v6 locally from v5. All 19 registered panel file paths were rebound to the v6 copies only after each copied panel SHA-256 matched the inherited registry hash.
- v6 includes 1,258,572 Open-Meteo AQ rows, 974,010 Open-Meteo weather rows and 1,015 OpenAQ Bronze measurement rows. All are historical Bronze events from before the new response capture was implemented; OpenAQ retrieval timestamp count and raw HTTP body hash count therefore remain zero.
- 22 unreadable Bronze Parquet files remain explicit warnings; originals were not modified.
- v6 canonical adapter: 19 panels covered, 5 adapter panels + 14 metadata-only, 1,026,359 canonical rows; all remain blocked.
- v6 PIT audit: 19 panels, 0 missing registry panels, 0 PIT-ready rows.
- Canonical Parquet integrity: 1,026,359 rows, 44 row groups, 13,623,855 bytes; all statuses blocked; artifact hashes and registry hash verified.
- Full unit suite: **502 passed, 13 skipped**. Ruff, compileall and git diff --check passed.
- Reports: `ML_OPENAQ_RESPONSE_LINEAGE_IMPLEMENTATION_2026-12-10.md`, `ML_MULTI_SOURCE_PANEL_BUILD_V6_2026-12-10.md`, `ML_MULTI_SOURCE_CANONICAL_ADAPTER_AUDIT_V6_2026-12-10.md`, `ML_MULTI_SOURCE_PIT_READINESS_AUDIT_V6_2026-12-10.md`.
- No live OpenAQ API request or ingestion job, Kafka publication, Databricks/Azure action, paid compute, training, deployment, registry/ML Gold, Git commit or push occurred.
