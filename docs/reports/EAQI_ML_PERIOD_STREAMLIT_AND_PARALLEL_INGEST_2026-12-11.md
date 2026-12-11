# EAQI ML Period-Level Streamlit and Parallel Ingestion Update

**Date:** 11 December 2026  
**Scope:** Local ML product completion and bounded live source ingestion  
**Execution boundary:** Local Docker services and local Kafka only; no Azure/Databricks compute or writes, no Git commit/push.

## Delivered

### Period-level forecast product
- Added a strict loader for the full 780-row grid: 26 governorates × 5 Cairo-local dates × 3 periods × 2 pollutants, including a SHA-256 sidecar check for the period prediction CSV.
- Validates the shared run manifest SHA-256, batch identity, unique forecast grain, exact coverage, non-negative finite predictions, period and pollutant sets, and explicit research-only release flags.
- Published the existing immutable batch's period predictions to the stable local Streamlit mount as `current_eaqi_period_pm25_pm10_5day_predictions.csv`.
- Updated page `06_AI_Five_Day_Research_Forecast.py` to let the user select governorate, date and period; it displays PM2.5 and PM10 separately, period trend charts, governorate comparison, run/source lineage, and CSV exports.
- Kept daily 24-hour summary and EPA-derived daily AQI separate from period-level PM predictions. No period concentration is mislabeled as AQI.
- Updated the daily publisher so future successful batches stage, validate, and publish the 780 period predictions alongside the daily summary and manifest. A batch is not accepted by the publisher unless both daily and period grids pass validation.

### Validation
- Complete Streamlit unit suite: **36 passed**.
- ML unit suite: **207 passed** (one non-blocking loky CPU-core detection warning).
- Python compile checks: passed.
- Ruff on modified Python files: **All checks passed**.
- Streamlit AppTest inside the running container: **0 exceptions**, 3 selectors, 6 metrics, 3 download buttons.
- Running Streamlit container loaded the stable current directory successfully: **130 daily rows and 780 period rows; 26 governorates; five dates**.

## Parallel live ingestion

Executed the existing local ingestion orchestration in the Airflow scheduler container using a distinct extraction reference.

| Source | Valid records | Rejected | Kafka acknowledged | Failed |
|---|---:|---:|---:|---:|
| OpenAQ API v3 | 7 | 0 | 7 | 0 |
| Open-Meteo Air Quality + Weather | 8,154 | 0 | 8,154 | 0 |
| **Total** | **8,161** | **0** | **8,161** | **0** |

- OpenAQ inspected four Egypt locations; all seven normalized latest measurements passed the existing ingestion validation and were published to local topic `openaq-measurements`.
- Open-Meteo fetched air-quality and weather records for 27 governorates and published to local topics `air-quality` and `weather`.
- Kafka producer returned a 100% acknowledgement rate for all 8,161 records.
- This run used local Kafka `kafka:29092`; it did not write to Event Hubs, ADLS or Databricks.

## Important ingestion boundary

The local Spark Bronze logs contain historical Kafka `describeTopics` timeout/disconnect warnings. Subsequent verification confirmed fresh Parquet output in all three Bronze destinations, the 7-record OpenAQ checkpoint increment matching the 7 accepted OpenAQ records, and exact parity between Spark checkpoint offsets and Kafka broker end offsets for all partitions of all three topics. Thus local Bronze persistence and zero lag at verification time are confirmed; the historical warnings remain a monitoring item, not an unresolved ingestion failure.

## ML release boundary

This work completes the missing period-level dashboard integration and makes the next daily publisher carry period predictions. It does not remove the scientific release blockers:
- The five-day holdout did not beat the seasonal baseline on both MAE and RMSE.
- The v9 multi-source PIT audit reported 0 PIT-ready rows across 19 panels.
- Provider availability/run identity is not verified for all historical feature rows.
- No independent station-label cohort has passed sensor, temporal, spatial and QA approval.
- The current model targets CAMS EAC4 modeled reanalysis, not ground-observed concentrations.

No retraining, model promotion, registry write, Forecast Gold publication, cloud inference, or production approval was performed. These gates remain closed rather than being bypassed.

## Next required work
1. Continue monitoring Spark Bronze health and checkpoint-to-broker offset parity; avoid checkpoint resets or service restarts unless a new failure is evidenced.
2. Capture response-bound retrieval and provider-availability metadata for new source vintages; do not infer historical availability.
3. Obtain and qualify CHMESR/EEAA station data and OpenAQ sensor QA before supervised validation.
4. Build a new forecast-vintage training/evaluation cohort and run untouched rolling-origin tests.
5. Only after the holdout and independent validation gates pass, calibrate prediction intervals, register the model and publish Forecast Gold.


## Post-ingestion Spark Bronze verification (11 Dec 2026, Cairo)

This section records the storage and offset evidence supporting the local Bronze persistence conclusion.

- The running `spark-bronze` driver is healthy and is writing Parquet files into the persistent Docker volume `egypt-air-quality_project_data` under `bronze/air_quality`, `bronze/weather`, and `bronze/openaq_measurements`.
- New Parquet writes were observed after the ingestion run in all three destinations: 8 files in `air_quality`, 10 files in `weather`, and 1 file in `openaq_measurements` modified after 23:50 Cairo on 10 Dec / early 11 Dec. The OpenAQ file was written at 00:55:13 Cairo on 11 Dec and is 10,245 bytes.
- The OpenAQ stream checkpoint advanced from partition offsets `{0: 321, 1: 605, 2: 627}` at batch 204 to `{0: 322, 1: 607, 2: 631}` at batch 205. The increments are 1 + 2 + 4 = 7 records, matching the 7 accepted OpenAQ records in the ingestion run. A new OpenAQ Parquet file was written at the same time window.
- At verification time, Kafka broker end offsets and Spark Bronze checkpoint offsets were identical for every partition: `air-quality` `{0: 25563, 1: 28430, 2: 26121}`, `weather` `{0: 87366, 1: 89087, 2: 88858}`, and `openaq-measurements` `{0: 322, 1: 607, 2: 631}`. This demonstrates zero outstanding offset lag for all three topics at the time of inspection.
- Therefore the 8,161 producer-acknowledged records (7 OpenAQ and 8,154 Open-Meteo combined Air Quality + Weather) were not merely accepted by Kafka: the Bronze streaming checkpoints subsequently caught up to the broker's current end offsets, with fresh Parquet output confirmed across all three datasets.

### Remaining ingestion caveats

- This is local Docker Bronze persistence only. It does not establish Azure Event Hubs, ADLS Gen2, or Databricks persistence for this particular run.
- The 7 OpenAQ records remain unsuitable as independent ground-truth training labels until sensor ownership, calibration/QA, temporal representativeness, and spatial representativeness are approved.
- The larger Open-Meteo batch is forecast/model output and supporting weather data; it must retain source lineage and must not be misrepresented as independent observed PM labels.
- Earlier Kafka broker and Spark timeout warnings remain in historical logs. The current stream was observed healthy, producing files, and at zero offset lag; no service restart, checkpoint reset, or destructive recovery was performed.

Verification evidence: Docker Compose health/status, Spark Bronze driver logs, Parquet modification times in the persistent volume, per-topic checkpoint JSON, and Kafka Python `end_offsets` read-only query from the Airflow scheduler container. No cloud writes and no Git commit/push were performed.


## Additional forecast-vintage capture and Airflow import correction (11 Dec 2026)

### Shared archive helper correction

A fresh archive-enabled run first exposed an integration defect: the Airflow image intentionally does not ship the root `ml` package, while the Open-Meteo pipeline imported the optional archive writer through `ml.evaluation`. The combined run therefore completed/published the OpenAQ stage (7 valid records), then failed before the Open-Meteo archive/publish stage. No Open-Meteo records from that failed attempt were published.

The archive implementation was moved to the runtime-neutral `ingestion.utils.forecast_vintage_archive` package. The previous `ml.evaluation.forecast_vintage_archive` import remains as a compatibility re-export, and the Open-Meteo pipeline now imports from the ingestion package. The focused ingestion + ML archive unit tests passed (14/14). The Airflow Scheduler image was rebuilt and the scheduler recreated; the container import smoke test passed.

### Fresh Open-Meteo ingestion with response-vintage capture

A second run was executed for Open-Meteo only, avoiding a second OpenAQ fetch. It produced:
- 8,154 valid normalized records, 0 rejected.
- 8,154 Kafka acknowledgements, 0 publish failures (100% acknowledged).
- 54 immutable source-response snapshot JSON files: 27 Air Quality and 27 Weather across 27 governorates.
- Snapshot archive copied into `data/staging/research/forecast_vintages/open_meteo/20261211T0125Z/`.
- 727,993 bytes of snapshot payloads, with `manifest.json` recording per-file SHA-256, source/governorate, retrieval timestamp, response hash and PIT status.

Important: the capture proves receipt of API responses at retrieval time; it does not prove provider publication availability time. The stored snapshot contains the parsed JSON response representation plus the exact HTTP response-body hash/byte count, not the original HTTP body bytes.

PIT audit of the 54 snapshots:
- Point-in-time eligible: 0.
- Provider run ID missing: 54.
- Provider run metadata not bound to exact response: 54.
- Weather provider model metadata unavailable: 27.
- Weather provider initialization/availability time missing or invalid: 27.
- Air Quality metadata was available in the response path but not bound to the exact response and did not supply verified run identity/availability.

These snapshots are useful for lineage, reproducibility, and future schema/metadata validation. They are **not** forecast-vintage feature rows eligible for model training and are not independent station observations. Open-Meteo Air Quality must not be treated as independent from CAMS.

### Bronze persistence verification — final parity confirmed

After the 8,154-record Open-Meteo publish, Spark Bronze caught up completely. The final read-only comparison showed exact equality between Spark's checkpoint source offsets and Kafka broker end offsets for every partition:

- `air-quality`: partition offsets `0=26781, 1=29628, 2=27323` on both Spark and Kafka.
- `weather`: `0=88898, 1=90597, 2=90352` on both Spark and Kafka.
- `openaq-measurements`: `0=324, 1=609, 2=634` on both Spark and Kafka.

The Open-Meteo batch increased Kafka offsets by 3,618 messages on `air-quality` plus 4,536 on `weather`, exactly 8,154. The separate partial OpenAQ stage increased its topic offsets by 7. Therefore, the 8,154 Open-Meteo records and 7 OpenAQ records from this continuation were consumed to the broker end offsets. Fresh Parquet output was present in the persistent Bronze volume: five recently written files for Air Quality (through 01:26), five for Weather (through 01:28), and a new OpenAQ file at 01:20:32. Zero offset lag was observed at final verification.

The earlier 7 OpenAQ records from the interrupted combined run were acknowledged and are represented in the OpenAQ Bronze checkpoint. They were not re-fetched in the corrected Open-Meteo-only run. Check downstream event-key deduplication before treating repeated latest measurements as distinct observations.

No Azure Event Hubs, ADLS Gen2, Databricks, or cloud writes were made. No Git commit/push was performed.


## Exact HTTP body retention and automatic manifest — 11 Dec 2026

The Open-Meteo clients now attach the original HTTP response bytes (Base64) to the source-response record for archive use only. The bytes are not copied into each normalized Kafka event. Snapshot creation validates that the decoded body length and SHA-256 exactly equal the response metadata; a mismatch raises an error. The raw body is stored alongside the parsed JSON, with its encoding, byte length, and checksum.

The ingestion pipeline now writes an atomic per-extraction manifest after the fetch/normalization stage. Each manifest records source/governorate, retrieval time, snapshot file checksum and size, original-response checksum, raw-body preservation, PIT eligibility, and blocking reasons. The existing `ml.evaluation.forecast_vintage_archive` import remains available as a compatibility re-export, while Airflow imports from the runtime-safe `ingestion.utils` package.

A fresh archive-only verification run at 01:30 Cairo:
- 27 Air Quality + 27 Weather source responses.
- 8,154 normalized records, zero rejected (not re-published to Kafka in this archive-only run).
- 54 snapshots and one automatically generated per-run manifest.
- Raw HTTP bodies preserved in all 54 snapshots.
- SHA-256 and byte-length validation passed for all 54/54 original response bodies.
- Point-in-time eligible: 0/54; provider run ID missing for all 54 and run metadata unbound to exact response for all 54.

Archive path: `data/staging/research/forecast_vintages/open_meteo/20261211T0140Z/`.

The earlier 01:25 capture remains as a parsed-response archive with response hashes; the 01:40 capture is the stronger audit artifact because it preserves the exact original response bytes.

### Focused validation

- Archive/ingestion unit tests: 14 passed.
- Ruff lint: passed.
- Ruff format check: passed after formatting.
- Python compile checks: passed.
- Airflow Scheduler image rebuilt and container recreated; runtime imports for the new archive writer and both Open-Meteo clients passed.
- The final Kafka-to-Spark checkpoint comparison had zero offset lag for all three topics and all partitions, with new Parquet files in the persistent Bronze volume.

PIT remains blocked for modeling despite stronger HTTP audit lineage. Provider publication availability and exact-response run identity are still unverified, and there is still no independent approved station-label cohort. No model was retrained or promoted on these snapshots.


## Canonical PIT v1.3 archive — 11 Dec 2026 01:35:13 EET

The authoritative current capture is `data/staging/research/forecast_vintages/open_meteo/20261211T013513_EET/`, with extraction reference `manual:open-meteo-pit-v13:2026-12-10T23:35:13.140647Z` and manifest `manifest-cc61a66ce803.json`.

This 54-snapshot archive (27 Air Quality + 27 Weather, all 27 configured governorates) uses snapshot schema **1.3**. It is the current canonical response-vintage archive because the extraction run reference is generated from the actual UTC start time rather than a manually estimated future timestamp.

Integrity checks passed 54/54:
- Schema version 1.3.
- Snapshot `retrieved_at_utc` equals the exact HTTP `response_received_at_utc`.
- Base64-decoded original HTTP response body SHA-256 matches the response metadata.
- Decoded body length matches the original HTTP byte count.

The later source-record creation timestamp is stored separately as `source_record_retrieved_at_utc`. PIT comparisons now use the response-received timestamp, not the later JSON parsing/normalization time.

The run fetched and normalized 8,154 records with zero rejects, generated the manifest automatically, and **did not publish Kafka messages**. PIT eligibility remains 0/54 for the existing provider-run identity/availability blockers. This strengthens auditability and prevents a timing false-positive; it does not remove the scientific release blockers.


## Final verification — 11 Dec 2026

- Broad unit run: **515 passed, 9 skipped** across ingestion, ML, and the updated research-forecast Streamlit tests. The 9 skips require `EAQI_IDENTITY_REGISTRY_TEST_DSN` pointing to an isolated PostgreSQL test database; that database was not configured for this run.
- One non-blocking Joblib warning reported that Windows physical-core discovery failed and logical cores were used.
- Targeted research forecast tests after formatting: **8 passed**.
- Ruff lint: passed for all modified Python source/test files.
- Ruff format check: passed.
- Python compile checks: passed.
- `git diff --check`: passed.
- Streamlit AppTest against the running container: **0 exceptions**, 3 selectors, 6 metrics, 3 download controls.
- Streamlit health endpoint: HTTP 200 / `ok`.
- Airflow Scheduler: healthy after final image rebuild; Spark Bronze: healthy; Streamlit: running.
- No Git commit/push, Azure writes, ADLS writes, or Databricks writes were made.

## Streamlit visual redesign and English-only UI — 11 Dec 2026

The Streamlit application now uses one shared visual system in `streamlit/ui.py`:
- Consistent navy/teal identity, branded sidebar, compact product topbar, typographic hierarchy, and responsive page spacing.
- Unified styling for KPI cards, tables, alerts, tabs, expanders, and buttons.
- No external font download dependency; system font fallbacks are used.

The English-only pass covers the main governorate-ranking dashboard and all six analytics/research pages, plus the separate Platform Operations dashboard. Governorate labels prefer the English-name fields; research selectors fall back to codes rather than Arabic labels when an English name is missing. The PM2.5/PM10, AQI, source-lineage, data-quality, and research-only disclaimers/semantics were retained.

The shared helper is copied into the Streamlit image and mounted into both Streamlit containers. Both images were rebuilt and the services recreated.

Validation:
- Arabic-script scan across all `streamlit/**/*.py`: **0 matches**.
- `python -m pytest testing/unit/streamlit -q`: **36 passed**.
- Ruff lint, Ruff formatting check, Python compile check, `git diff --check`, and `docker compose config --quiet`: all passed.
- Streamlit AppTest: main dashboard plus pages 01–06, **0 exceptions on all seven**.
- Platform Operations AppTest: **0 exceptions**.
- Main Streamlit and Operations health endpoints: **HTTP 200 / ok**.
- Airflow API Server returned to healthy status after Compose recreated the dependency; Airflow Scheduler remained healthy.

No Git commit/push or cloud data writes were made.
