# EAQI Parallel Remediation and Readiness Review — 2026-12-10

## Executive status

This pass continued the existing EAQI repository in place. It did not train or register a model, publish a production DWH schema, reset any production checkpoint, alter Azure resources, or push to GitHub.

| Workstream | Result |
|---|---|
| Snapshot export failure | Root cause class identified; safe GET-only retry added and unit-tested |
| Kafka / Bronze / Silver recovery | Read-only checkpoint inventory and idempotency tests passed; full cross-system reconciliation remains partial |
| CAMS EAC4 checksums | 96 manifests / 314 SHA-256 references checked; 314 matched, 0 unmatched |
| DWH Gate 0 | Still OPEN / schema freeze NO-GO; owner approvals cannot be inferred or self-approved |
| ML dataset | Research candidate verified; not training-approved; no training performed |
| MLOps / final tests | Non-Spark suite passed; no model lifecycle deployment attempted |
| Lovable console | Companion console built and browser-checked on Overview and Gate 0; not published |

## 1. Snapshot export failure investigation

Airflow logs for scheduled run 2026-12-09T21:25:00+00:00 show both attempts of export_aqi_snapshot failing while reading the Databricks Jobs API runs/get-output response. The Python HTTP client raised http.client.IncompleteRead from its chunked-response reader. The failure occurred in the response-body read path, after Databricks job submission/monitoring, rather than in the AQI Gold transformation or snapshot validation logic.

The next scheduled run (22:25 UTC) completed all five pipeline tasks. Its export task returned validation_status=passed, wrote 2,197,607 bytes, and verified the 27-governorate snapshot.

### Remediation applied locally

- Added bounded retry/backoff for transient transport/read failures on Databricks HTTP GET requests.
- Retries are limited to GET because those calls are read-only.
- POST requests such as jobs/run-now are deliberately not retried by this helper, avoiding accidental duplicate job submissions.
- Added regression tests proving GET retries after IncompleteRead and POST does not retry.

Validation: the focused retry + identity/lineage test group passed (46 tests). The change remains local and uncommitted.

## 2. Kafka → Bronze → Silver reliability review

Read-only local checkpoint inventory found persisted Bronze offset/commit logs for:
- air_quality: latest checkpoint batch 94
- openaq_measurements: latest checkpoint batch 203
- weather: latest checkpoint batch 637

Silver checkpoint commit positions were also present (air_quality 265, openaq_measurements 263, weather 200). These Silver positions are file-source/log offsets and are not numerically comparable to the Kafka source offsets in Bronze. The local Silver profile remains stopped; the current scheduled Databricks pipeline is the active Bronze/Silver execution path.

The latest Databricks scheduled pipeline succeeded through source publishing, Bronze AvailableNow, Silver AvailableNow, AQI Gold, and snapshot export. The focused batch-identity, source-batch lineage, manifest-last publication, and cross-batch identity registry tests passed. They cover deterministic batch identity, same-batch replay, cross-batch duplicate detection, conflict preservation, and concurrent registry writes.

**Remaining limitation:** a complete offset-to-manifest reconciliation across Kafka/Event Hubs, Bronze, active Databricks Silver, and ADLS was not established in this pass. No production checkpoint was reset or replayed. An isolated Spark replay/restart probe was attempted with a separate path and limited executor allocation; its final completion status is recorded separately after the run.

## 3. CAMS EAC4 checksum verification

A recursive audit of CAMS EAC4 research manifests and local candidate files reported:
- 96 CAMS EAC4 manifest.json files scanned.
- 326 local candidate .zip, .nc, .csv, and .parquet files hashed.
- 314 SHA-256 references found in manifests.
- 314 references matched an available local file hash.
- 0 unmatched SHA-256 references.

This includes monthly PM2.5/PM10 source archives for 2024–2025, annual model-level-60 gas source archives, and EAC4 supervised-research input CSV hashes. The EAC4 supervised research manifest remains RESEARCH_ONLY_NOT_TRAINING_APPROVED.

Checksum agreement proves local artifact integrity against the manifests; it does not establish source redistribution rights, scientific validity as ground truth, or approval for operational forecasting.

## 4. DWH Gate 0 disposition

The pre-schema validator passed its technical artifact checks:
- YAML/JSON contract parsing.
- 27-governorate crosswalk and CAPMAS boundary-code consistency.
- Source registry and metric-map consistency.
- UM003 remains quarantined.
- Model outputs remain excluded from ground-observation facts.
- Point-in-polygon geography policy and source-label preservation.
- Draft manifest schema, SHA-256 manifest-last publication policy, deterministic batch identity, and partition policy.

Validator result remains:
- PRE_SCHEMA_ARTIFACTS_VALID=YES
- SCHEMA_FREEZE_GO=NO

Gate 0A is ready for owner review, not approved. Open items include CAPMAS boundary licensing/vintage, source-label conflict policy approval, OpenAQ metadata-history ownership/retention, exact Open-Meteo model/run binding limitations and consumer wording, US AQI labeling, and owner approval of the batch-identity vector and source/consumer contracts. Gate 0B Azure production go-live remains out of scope for the current LinkedIn showcase objective.

No engineering agent can grant legal rights or substitute for data-owner approval. Therefore Gate 0 was not marked closed and no production DWH schema/publication was started.

## 5. ML data readiness and MLOps

The existing CAMS EAC4 supervised research candidate manifest was checked:
- 59,211 paired period rows.
- 59,157 complete paired period rows.
- 54 incomplete year-boundary period rows remain excluded.
- 118,314 pollutant-specific candidate target rows.
- Four input CSV SHA-256 values match the manifest.

The cohort is modeled atmospheric reanalysis, not ground-monitor truth or an operational forecast. Availability time and forecast origin are null. It remains research-only and is not approved for training. OpenAQ observation coverage remains sparse and is not yet an approved nationwide target cohort.

Accordingly:
- No training dataset was promoted to an approved ML input.
- No model was trained, evaluated, registered, or deployed.
- No ML DAG, model registry, or production inference schedule was activated.
- Dataset/feature lineage, point-in-time admissibility, observation-based target validation, rolling-origin evaluation, and owner data approval remain gates before training.

## 6. Snapshot coverage and contract-test correction

The current AQI snapshot is structurally valid and fresh, with 27 current governorates and 1,323 series rows. It contains 49 distinct hourly timestamps, balanced across 27 governorates (49 rows each), with 1,323 unique time/governorate grains and all series rows marked complete.

The old repository tests hard-coded 1,485 series rows, which no longer matched the validated snapshot. The tests were changed to assert the snapshot's own fact-row count, the 27-governorate balanced panel, unique grains, and complete-row status rather than a stale constant.

A separate coverage caveat remains: the snapshot metadata declares a 48-hour forecast window, while forecast_rows=675 represents 25 forecast-side hourly rows per governorate. The current export validation checks non-empty series and freshness but does not prove the full 48-hour forecast horizon. This is recorded as a follow-up source-coverage/quality-gate item, not silently treated as full-horizon coverage.

## 7. Automated validation

- Focused retry + batch identity + source lineage + cross-batch registry tests: 46 passed.
- Updated AQI snapshot contract tests: 2 passed.
- Full non-Spark regression suite: 402 passed, 11 skipped, 1 deselected.
- Ruff on changed Python files: passed.
- Python compile check for the Databricks Jobs client: passed.
- Airflow DAG import-error check: no import errors reported.
- Docker Compose configuration validation: passed.
- git diff --check: passed.

The full suite emitted one non-blocking Joblib warning because Windows could not determine physical CPU cores and fell back to logical-core count.

## 8. Lovable companion console

Created EAQI Governance Console as a read-only companion app. It includes Overview, Pipeline Reliability, Source Registry, DWH Gate 0, ML Data Readiness, MLOps Readiness, and Audit Log views. It uses static snapshot facts only, marks unknown evidence as pending, and explicitly warns that it is not connected to production APIs or an operational control plane.

Overview and Gate 0 filtering were browser-checked. The project is ready in Lovable but remains unpublished. It is separate from the existing Streamlit dashboard.

## Change and safety boundary

- No Git commit or GitHub push.
- No model training or model registration.
- No production DWH schema freeze or Gold publication.
- No Kafka offset, Spark checkpoint, volume, source data, or Azure resource reset.
- The only orchestration-code change is the local GET retry hardening in airflow/dags/databricks_jobs.py, with unit coverage.
- Existing unrelated working-tree changes and research artifacts were preserved.

## 9. Silver occurrence-level idempotency correction — additional validation

A focused replay review found that the Silver batch writer removed repeated logical measurements across distinct extraction occurrences because its final batch dedupe key omitted source_batch_ref. The dedupe key now includes (record_id, content_fingerprint, source_batch_ref), preserving distinct retrieval occurrences while remaining idempotent for exact same-occurrence replays. The change is in local code only and has not been rolled onto the running production stream or its existing checkpoint.

Validation:
- New isolated Docker Spark regression proving the same logical measurement in two source batches survives and exact replay remains idempotent: **1 passed**.
- Isolated Spark 3.5.7 Bronze→Silver replay/restart probe against 1,574 Bronze input rows: batch replay stable at 808 persisted valid rows; same checkpoint restarted with row count unchanged at 1,616. **S6_IDEMPOTENCY_AND_RECOVERY=PASS**.
- Full Docker Spark unit suite: **22 passed, 5 skipped**.
- Existing live production checkpoints were not changed. The new key changes state semantics, so production rollout still requires a reviewed checkpoint migration / new checkpoint strategy and a cross-system offset-to-manifest reconciliation.

## 10. Lovable publication access note

The EAQI Governance Console was created and is currently published publicly at https://nile-air-quality-governance.lovable.app. The project editor access is workspace_edit, but the published site audience is public. The Lovable connector does not expose an unpublish action. The site must be taken offline from Lovable Project settings → Unpublish. On the current plan, private publication requires naming invited people: Publish → “Who can view your site?” → Invite only → add named viewers. Workspace-wide private audience requires Business/Enterprise. No app content or data was changed during the access check.

## 11. ML training preparation — final 2026-12-10 update

A fail-closed ML training release gate was added to all four existing PM2.5 CLI fitting paths (baseline training, experiment runner, weather experiment and multi-horizon evaluation). Each CLI checks a scoped owner-approved JSON release record, exact dataset manifest SHA-256, immutable data snapshot ID, source cohorts, feature-set version, ordered feature columns and a named approval reference before any data-fitting or artifact write. The required approval file is currently absent; only a pending template exists. A direct CLI invocation was tested and stopped before fitting or writing a model.

The EAC4 target-only cohort passed 22 structural/data-integrity checks: 59,211 paired periods; 59,157 complete; 54 incomplete year-end evening/night groups; 118,314 eligible pollutant target rows (59,157 each PM25/PM10); 27 governorates across 2024–2025; zero cross-pollutant order violations; all reviewed source checksums matched.

A separate retrospective research feature candidate was generated at `data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/`: **117,990 rows, 47 features, 27 governorates**, split chronologically into 82,566 train / 17,712 validation / 17,712 test rows. Features are prior-period EAC4 meteorology (t2m/d2m/u10/v10/msl, lags 1–3), calendar/period and governorate indicators. Same-period meteorological predictors are excluded. All feature values are finite. This remains a retrospective EAC4 reanalysis research product: availability at historical forecast origins is not proven, no forecast vintage archive is qualified, and operational forecast eligibility remains false.

Operational and research preflight checks both returned BLOCKED as intended because no named-owner approval file exists; the operational path is additionally blocked because EAC4 reanalysis is not a historical forecast vintage and per-row availability-time admissibility is not proven.

Validation: training-gate tests 6 passed; feature-builder lag-order test 1 passed; full ML unit suite 51 passed (one non-blocking Windows Joblib physical-core warning); Ruff/compile/YAML parsing passed. No model fit, registry write, ML Gold publication, production schedule, Git commit or GitHub push occurred. See `docs/reports/ML_TRAINING_PREPARATION_VALIDATION_2026-12-10.md` and `data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/manifest.json`.

## 12. Owner-gated EAC4 research runner and final regression

Added `ml/training/train_eac4_reanalysis_research.py`. Its first runtime action checks task-scoped release authorization. It consumes only the exact manifest path returned by the approved release record, then (only after approval) would compare HistGradientBoosting and ExtraTrees on validation, refit on train+validation, evaluate the locked test split against a governorate-period climatology baseline, and write research-only artifacts under the snapshot ID. The runner was not trained; the direct CLI probe stopped at the missing approval record before dataset loading or artifact-directory creation.

The release gate now verifies not only the approved manifest SHA-256 but also every manifest-declared output artifact hash. A tampered output file blocks release even when the manifest file itself has not changed.

Final tests after adding the manifest-bound runner:
- Full ML unit suite: **54 passed, 1 non-blocking Joblib warning**.
- Full non-Spark regression suite: **412 passed, 12 skipped, 1 deselected, 1 non-blocking Joblib warning**.
- Training-gate tests: **7 passed**; EAC4 research-runner tests: **2 passed**.
- Full Docker Spark suite from the prior pass: **22 passed, 5 skipped**.
- Ruff, compileall, YAML parse and `git diff --check`: passed.

No production model registry, ML Gold, inference deployment or schedule was activated. DWH Gate 0 remains OPEN pending owner and operational evidence.
