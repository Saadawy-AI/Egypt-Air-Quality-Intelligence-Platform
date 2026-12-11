# Azure Bronze Historical Source Audit — ML Readiness

**Date:** 2026-12-09  
**Execution:** Azure Databricks Serverless, read-only job  
**Job ID:** 955533199352712  
**Run ID:** 698878616817473  
**Source:** ADLS Gen2 `bronze` filesystem, `eaqi` dataset root  
**Writes:** None. No Bronze, Silver, Gold, checkpoint, or model artifacts were modified.

## Executive finding

The Azure Bronze layer contains **18,186 Parquet records**, but its larger row count does **not** represent a longer historical AQI time series. The AQI and weather records are seven repeated forecast extractions over the same two-day valid-time window. Bronze preserves repeated source responses and lineage; it does not currently contain multi-month or multi-season governorate AQI target history.

The next step is not to blindly copy every Bronze row into Silver and then Gold. Use Bronze as the immutable raw source, construct a lineage-aware and vintage-aware Silver history, and publish a qualified ML Gold dataset only after target semantics and temporal coverage pass.

## 1. Azure Bronze inventory

| Dataset | Bronze rows | Governorate coverage | Event-time range (UTC) | Retrieval mode / source type |
|---|---:|---:|---|---|
| `air_quality` | 9,072 | 27 | 2026-12-08 00:00 → 2026-12-09 23:00 | forecast / model_output |
| `weather` | 9,072 | 27 | 2026-12-08 00:00 → 2026-12-09 23:00 | forecast / model_output |
| `openaq_measurements` | 42 | Cairo only | 2023-09-25 15:00 → 2026-12-08 23:00 | latest / ground_observation |
| **Total** | **18,186** | — | — | — |

The AQI and weather datasets each contain exactly 336 records per governorate (27 × 336 = 9,072). Payloads are all distinct by SHA-256 within each dataset, with no null or unparseable payloads in this audit.

## 2. Why Bronze has more rows than Silver

The AQI Bronze profile shows:
- 7 distinct extraction runs.
- 182 distinct source batch references.
- 189 distinct response hashes.
- 9,072 rows, all marked `retrieval_mode=forecast`.
- All rows request `requested_forecast_days=2`.
- All rows identify `cams_global`.
- All rows retain `metadata_binding_status=latest_model_metadata_not_bound_to_individual_response`.

The count pattern is consistent with repeated collection of the same two-day forecast window across multiple extraction runs, not a historical backfill. The seven retrievals must not be treated as seven independent historical target periods. The provider metadata's latest model initialization is not bound to each response and must not be promoted to a verified forecast-run identifier.

The Bronze Kafka-position integrity check also completed successfully:
- Air quality: 9,072 rows; 0 duplicate `(topic, partition, offset)` positions.
- Weather: 9,072 rows; 0 duplicate positions.
- OpenAQ: 42 rows; 0 duplicate positions.
- Total: 18,186 rows; 0 duplicate Kafka positions.

## 3. Historical coverage by source

### Open-Meteo Air Quality
- 9,072 rows across all 27 governorates.
- Event time spans only 48 hourly timestamps (two UTC calendar days).
- 9,072/9,072 rows have non-null US AQI.
- 9,072/9,072 rows have non-null PM2.5.
- US AQI range in raw payloads: 34–627.
- PM2.5 range: 3.5–196.5 µg/m³.
- Every record is forecast/model output, not a ground observation.

This is useful for validating ingestion and transformation contracts, testing duplicate/vintage handling, and benchmarking the provider over the available short horizon. It is not sufficient supervised history for seven-day model training.

### Open-Meteo Weather
- 9,072 rows across all 27 governorates.
- Same two-day event-time window.
- All records are forecast/model output.
- Records preserve the same repeated-extraction pattern.

Weather forecasts are not historical AQI labels. Historical backtests may use only the weather forecast vintage that would have been available at each simulated issue time. Realized or later-revised weather must not leak into model features.

### OpenAQ
- 42 rows, all mapped to Cairo.
- Event dates represented in this Bronze snapshot: September 2023, March 2025, and December 2026.
- Retrieval mode is `latest`, source type is `ground_observation`.

OpenAQ remains a separate observational cohort for potential Cairo cross-checks. It is too sparse and geographically narrow to serve as a 27-governorate target series. Do not infer governorates for records lacking a valid provider geography mapping.

## 4. Implications for the Bronze → Silver → Gold path

1. **Keep Bronze immutable.** It is the raw replayable record of what arrived, including repeated forecast pulls and source lineage.
2. **Do not blindly append all repeated forecast rows as independent labels.** Silver must preserve retrieval/issue time and source batch lineage. Collapse exact duplicates only when the full source identity and payload semantics prove equivalence.
3. **Do not manufacture a provider vintage.** Preserve `extraction_run_ref`, `retrieved_at_utc`, `source_batch_ref`, request parameters, and response hash. Provider initialization binding remains unknown unless proven by the response contract.
4. **Keep observed and modeled targets separate.** OpenAQ ground observations and Open-Meteo/CAMS model outputs are distinct source cohorts.
5. **Keep Gold domains separate.** Existing monthly PM2.5 Analytics Gold is not an hourly US AQI ML target and must not be expanded into hourly labels.
6. **Use ML Gold only for qualified training-ready snapshots and artifacts.** No training, registration, inference, or scheduled retraining is authorized by this audit.

## 5. Ingestion setting change is not retroactive

The current ingestion code now defaults `OPEN_METEO_FORECAST_DAYS=7`, and the focused client tests previously passed (11 passed). However, every AQI/weather row in this Bronze snapshot still records `requested_forecast_days=2`, because these records were extracted before that setting change. A future source extraction is required to produce new seven-day-requested records. The separate live API audit already showed that CAMS AQI values do not populate all seven requested dates; the request parameter alone does not create a seven-day provider horizon.

## 6. Recommended next implementation sequence

1. Build a **Bronze-to-Silver historical audit/backfill path** that reads existing ADLS Bronze Parquet in batch mode, validates envelope and record schemas, and emits row-level acceptance/quarantine metrics without reusing or resetting the live streaming checkpoint.
2. Add a Silver forecast-response snapshot model keyed by source batch/extraction run/response hash and valid time. Keep `provider_vintage_id` nullable/unknown until it can be verified.
3. Investigate historical AQI target options separately: archived CAMS forecast runs with documented issue-time semantics, a suitable CAMS/reanalysis product with its own target label, and OpenAQ only where observational coverage exists.
4. Re-profile the resulting Silver history by governorate, local date, three daily periods, native model cadence, and source cohort.
5. Publish an ML Gold candidate only after target history, leakage-safe feature availability, and coverage gates pass.

**Decision:** Bronze contains useful replayable data and provenance, but the present Azure Bronze contents do not solve the historical AQI label-depth blocker. Proceed with a controlled Bronze-to-Silver audit/backfill design; do not launch model training or ML Gold publication yet.
## 7. Controlled Silver replay execution status

A separate Serverless notebook and one-time job were created for a versioned batch replay into the isolated Silver namespace `eaqi/ml_source_replay_v1/run_id=bronze_replay_20261209_v1`. The implementation preserves the full source envelope, retrieval time, extraction run, response hash, payload hash, valid/event-local time, and three-period assignment. It does not reuse the live Silver streaming checkpoint and does not write to canonical Silver dataset paths.

- First execution attempt stopped before writing data because Spark Connect Serverless does not support the `errorifexists` save mode.
- The writer was corrected to use `overwrite` only after a fail-closed check that the unique replay run namespace does not already exist.
- The corrected run is queued behind the job's `max_concurrent_runs=1` limit. Its final result and Silver read-back counts are not yet confirmed.
- No Gold output was created. The failed attempt occurred at the first write operation, so it did not publish the replay dataset.

Do not treat the Silver replay as complete until the corrected run reaches `SUCCESS`, the manifest is present, and persisted read-back counts match the Bronze input counts.
## 8. Corrected replay and follow-up profile — final status

The corrected Bronze-to-Silver replay has now completed successfully:
- Job `825445820540290`, Run `169057613818285` — `SUCCESS`.
- Air Quality: 9,072/9,072 accepted, 0 quarantined, 27 governorates, 7 extraction runs.
- Weather: 9,072/9,072 accepted, 0 quarantined, 27 governorates, 7 extraction runs.
- OpenAQ already in Azure Bronze: 42/42 accepted, 0 quarantined, Cairo only.
- Total: 18,186/18,186 accepted, 0 quarantined.
- Persisted read-back counts matched accepted counts for all three datasets; manifest was published in the isolated replay namespace.

A separate read-only temporal profile completed successfully (Job `846219219044570`, Run `190090251205308`). It confirmed that every governorate/valid-hour pair has exactly seven snapshots from seven extraction runs, but only 48 distinct valid-time hours exist. The runs all cover the same 2026-12-08 00:00 through 2026-12-09 23:00 UTC interval. Thus repeated snapshots do not add historical target depth.

Additional local source investigation found `data/staging/openaq_pm25_historical.jsonl` with 20,031 valid PM2.5 records across three Cairo sensors, 34 calendar months, 2022-06-20 through 2026-11-23. A CAPMAS polygon audit maps all 1,811 records missing a governorate, plus all 703 records in the recent companion file, uniquely to Cairo. The recent companion file has 701 exact overlaps and 2 new identities versus the 20,031-row historical file; combined unique count is 20,033. These local files are not in the audited Azure Bronze and were not uploaded.

Official CAMS catalogue research identifies EAC4 global reanalysis as a promising historical PM2.5 target candidate (3-hourly, 0.75° grid, 2003–2025 current catalogue coverage, surface PM2.5 available). The separate CAMS Global forecast archive supports historical forecast-cycle reconstruction and up to five forecast days, with hourly surface fields on a 0.4° grid. Both are modeled products and must remain distinct cohorts. See `docs/reports/ML_HISTORICAL_SOURCE_FEASIBILITY_2026-12-09.md` for the full source matrix and release gates.

**Updated decision:** Bronze-to-Silver replay is complete. The current Azure AQI/Weather forecast records are not a historical training dataset. The next practical path is an ADS EAC4 pilot into a dedicated Azure Bronze namespace, then PySpark Silver and a qualified ML Gold candidate. ADS credentials are not currently configured in Databricks (no secret scopes were found, and no ADS/CAMS credential variable names were found in the project `.env`).