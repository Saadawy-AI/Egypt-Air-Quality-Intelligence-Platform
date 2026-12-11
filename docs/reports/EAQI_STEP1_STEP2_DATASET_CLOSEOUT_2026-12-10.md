# EAQI — Source Qualification and Five-Day Dataset Closeout

**Date:** 10 December 2026
**Product contract:** PM2.5 and PM10 separately; 26 governorates (Damietta excluded); three Cairo-local periods; five complete future dates.

## Executive decision

- **Step 1 — Source qualification: CLOSED WITH FINDINGS.** Available sources were tested and their usable roles and limits are recorded. No currently available source, alone or in an approved combination, satisfies the five-complete-day operational particulate forecast contract.
- **Step 2 — Operational training dataset: BLOCKED.** A complete five-day, 26-governorate research/emulation candidate has been built and integrity-checked, but it is not an operational training dataset. Its targets are CAMS EAC4 modeled reanalysis, and the archived NOAA GFS predictors have no verified provider-availability timestamps. It has zero point-in-time-eligible and zero operationally eligible rows.

This distinction is intentional. A research proxy cannot be labelled operational, and modeled reanalysis cannot be represented as measured pollution.

## 1. Product and geography contract

| Item | Accepted definition |
|---|---|
| Geography | 26 CAPMAS governorates supported by the approved product scope |
| Exclusion | Damietta (CAPMAS code 11); no out-of-polygon cell or proxy substitution |
| Morning | 06:00–12:00 Africa/Cairo |
| Midday | 12:00–18:00 Africa/Cairo |
| Evening/night | 18:00–06:00 on the next Cairo-local date |
| Pollutants | PM2.5 and PM10 retained as separate values and targets |
| Horizon | Five complete Cairo-local dates after issue date |
| Missing data | No zero-fill, interpolation, persistence substitution or weather-to-PM substitution |

The fifth evening/night period ends at 06:00 Cairo time on the sixth calendar date after issue. This requires at least 136 hours from a 12 UTC issue or 148 hours from a 00 UTC issue, before any provider publication delay.

## 2. Qualified source inventory

| Source | Evidence / result | Decision and allowed role |
|---|---|---|
| CAMS Global direct ADS | Two 1 Dec 2026 runs tested; PM2.5 and PM10 finite for 121 hourly leads (0–120h); 0.4° grid; spatial support for 26/27 governorates; NetCDF and ZIP hashes verified | Structurally qualified for the 26-governorate research/forecast-output role. Not enough horizon for five full Cairo-local dates. |
| Open-Meteo Air Quality (CAMS Global) | Live response on 10 Dec 2026; 26 governors; 121 finite PM2.5 and PM10 hours each; 47 later hourly slots null despite a 168-hour axis; only three complete future Cairo dates | Qualified as a live CAMS mirror for the captured response, not an independent model, and not a five-day complete PM input. Run metadata was retrieved separately and is not bound to that exact response. |
| Open-Meteo Weather | 26 governors; 168/168 weather hours across five dates | Optional predictor candidate only. Does not supply missing PM targets. |
| CAMS EAC4 reanalysis | 2024–2025 PM2.5/PM10 retrospective period aggregates and research feature candidates exist | Research labels/features only. Not ground-monitor truth, not a forecast vintage, and not PIT-qualified. |
| NOAA GFS 0.25° archive | 104 historical issue cycles, forecast initialization/lead represented, archived weather fields; selected 5-day window can be built | Predictor candidate for a research emulator only. Original provider publication/availability time is not verified; response time cannot be assumed from initialization. |
| OpenAQ | 4 locations, 12 sensors, 4 PM2.5 sensors and no PM10 sensors; none passed all station QA, calibration, owner and availability gates | Sparse point-reference diagnostics only; not governorate-area labels and not approved for supervised training. |
| CHMESR / EEAA | User-confirmed CHMESR permission is recorded; no actual station data release, dictionary or QA/calibration package is present in the project workspace | Skipped at this stage under the agreed source-handling approach. Permission alone is not a measurement dataset. |
| NASA GEOS-CF | Documentation indicates a five-day research forecast; no Egypt-specific extraction/qualification was performed | Unqualified comparator candidate; does not solve the five-day lead requirement. |
| ECMWF AIFS-COMPO | 10-day composition forecasts announced; machine-readable forecast data not yet available in a qualified form in this project; PM-specific 10-day skill and Egypt performance not established | Priority future candidate only. No chart scraping or inferred data created. |

### Source qualification verdict

CAMS Global's tested 120-hour particulate horizon is shorter than the required 136/148 hours. The live Open-Meteo particulate response gives three complete dates, while its weather response gives five. The five-day weather response cannot be used to fill missing PM. No eligible national station-labelled dataset is currently available. AIFS-COMPO remains unqualified until usable data and response-bound provenance are accessible.

## 3. Five-day 26-governorate dataset built

A reproducible local builder was added:

- scripts/build_eaqi_five_day_26gov_research_dataset.py

It derives a strictly scoped cohort from the already frozen and separately research-approved NOAA GFS → CAMS EAC4 emulation archive. It does not create new source observations or claim that this parent research approval applies to the derivative.

**Dataset folder:**
data/staging/research/eaqi_five_day_26gov_noaa_gfs_eac4_emulation_v1/

| Metric | Built result |
|---|---:|
| Rows | 81,120 |
| Governorates | 26 |
| Historical forecast origins | 104 |
| Rows per origin | 780 = 26 × 5 dates × 3 periods × 2 pollutants |
| PM2.5 rows | 40,560 |
| PM10 rows | 40,560 |
| Morning / Midday / Evening-night rows | 27,040 each |
| Train / validation / test rows | 56,160 / 12,480 / 12,480 |
| Train / validation / test issue origins | 72 / 16 / 16 |
| Feature columns | 37 (Damietta one-hot removed) |
| Forecast lead range represented | 9–138 hours |
| Target temporal coverage minimum | 100% |
| Feature spatial coverage minimum | approximately 100% |
| Duplicate rows at issue/date/period/governorate/pollutant grain | 0 |

The builder applies both the lead cutoff and the explicit local-date window (issue-local date +1 through +5). The explicit date filter prevents a historical 18 UTC issue cycle from pulling partial sixth-day periods into the five-day cohort.

### Integrity and lineage checks

- Each of the 104 origins has exactly 780 rows, 26 governors, five target dates, three periods and two pollutants.
- Chronological split membership is preserved at issue-origin level; no origin crosses splits.
- PM2.5 and PM10 remain separate target values.
- All selected target labels are eligible under the parent research cohort's structural checks; native sample counts are complete and no missing target samples were filled.
- Forecast lead recomputes exactly as valid time minus initialization.
- All selected model features and target values are finite; target values are non-negative.
- No Damietta rows or Damietta one-hot feature are retained.
- All 81,120 rows retain null forecast-availability time; verified-availability rows = 0; PIT-eligible rows = 0; operationally eligible rows = 0.
- The derivative manifest explicitly sets training_approved=false; the parent's approval is not inherited.

### Dataset identifiers and hashes

- Dataset snapshot ID: b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2
- Parquet SHA-256: 0489ac55209c6cd03259300913801801a1a12eaf405f884d8e78ebffc942d36a
- Manifest SHA-256: 80c99f7bb1f5cd0a6c9e4a2b336824d001604e7a937fd3448160edb21bf70755

Main artefacts:
- training_cohort_5day_26gov.parquet — full dataset
- training_cohort_preview.csv — first 200 rows
- dataset_profile.json — coverage and split summary
- manifest.json — lineage, feature schema, eligibility flags and SHA-256 hashes
- existing_model_5day_26gov_test_metrics.json — read-only evaluation of previously generated model predictions, scoped to this five-day/26-governorate slice
- README.md — interpretation and use restrictions

## 4. Existing-model five-day holdout check

The existing NOAA GFS → CAMS EAC4 research model predictions were filtered to the same 26-governorate/five-date test slice. This step did not train, tune or refit a model.

| Target | Rows | Model MAE | Baseline MAE | Model RMSE | Baseline RMSE | Beats both MAE and RMSE? |
|---|---:|---:|---:|---:|---:|---|
| PM2.5 | 6,240 | 13.708 | 13.535 | 20.899 | 21.422 | No |
| PM10 | 6,240 | 20.330 | 20.234 | 30.888 | 31.229 | No |

The model improves RMSE but is worse on MAE for both targets. Under the project's predeclared two-metric rule, the seasonal governorate baseline remains preferred. These metrics measure emulation of CAMS EAC4 modeled reanalysis, not independent air-quality forecast skill.

## 5. Final gate status

| Gate | Status |
|---|---|
| Step 1: source inventory, technical checks, roles and limitations | **CLOSED WITH FINDINGS** |
| Build a complete five-day, 26-governorate research candidate | **COMPLETE** |
| Freeze research cohort schema, lineage and hashes | **COMPLETE** |
| Operational measured-PM target qualification | **BLOCKED** |
| Historical point-in-time feature / provider-availability qualification | **BLOCKED** |
| Five-day operational PM source with complete three-period coverage | **BLOCKED** |
| Operational training release approval for the derived snapshot | **NOT GRANTED** |
| Operational training / deployment readiness | **BLOCKED** |

## 6. Conditions to reopen operational dataset construction

1. Qualify a five-day-or-longer PM2.5/PM10 source for all 26 governors and all three periods, with exact response-bound run/version, issue time, availability time, retrieval time, valid time, units and source hash. AIFS-COMPO may be revisited only after machine-readable data and PM coverage are available.
2. Obtain an actual measured station dataset (for example the already-authorized CHMESR/EEAA release) with station inventory, data dictionary, averaging windows, quality flags, QA/calibration evidence, geospatial coordinates and provenance. Do not replace these labels with EAC4.
3. Prove each feature was available at or before the forecast origin using row-level as-of rules; retain the source response and availability evidence.
4. Rebuild and freeze a separate operational dataset manifest, run leakage-safe chronological validation against independent observations and baselines, and seek a new approval scoped to that exact manifest/hash.

## Execution boundary

No API ingestion, external data request, Azure/Databricks/paid-cloud job, Airflow run, model training, model registry write, ML Gold publication, production inference, deployment, Docker build/restart, Git staging, commit or push was performed in this closeout. Existing local changes, backups and research artifacts were preserved.


## 7. Databricks CLI read-only verification (10 Dec 2026)

Databricks CLI v1.30.0 is installed and authenticated through the EAQI-READONLY profile. Unity Catalog metadata access succeeded. The project catalog exposes one default schema with 16 tables. The registered EAC4 concentration tables are PM2.5-only; the 48-hour forecast view contains AQI subindices rather than PM concentration targets; and the generic monthly metric fact has insufficient daily-period grain. No registered five-day PM2.5 + PM10 three-period training table was found.

At inspection, the Serverless Starter Warehouse was STOPPED and there were no active clusters (7 recent cluster records were all TERMINATED). No compute was started, no SQL statement was executed, and no Databricks job was run. The generic monthly metric values and exact PM10 metric presence remain unverified until a read-only SQL query can be executed.

Detailed metadata audit: docs/reports/EAQI_DATABRICKS_CLI_READONLY_AUDIT_2026-12-10.md.


## 8. Follow-up SQL verification after explicit user authorization

The note in section 7 records the earlier metadata-only audit before SQL permission was granted. It is superseded by the follow-up completed on 10 December 2026: the Serverless Starter Warehouse was started temporarily, nine read-only SELECT statements succeeded, and the warehouse was stopped and confirmed STOPPED. No Jobs, cluster starts, writes, DDL, or data modifications were performed.

The SQL evidence found only PM2.5 as a registered concentration metric; the monthly fact has 324 PM2.5 rows for 27 governorates over 12 monthly keys. The EAC4 three-hourly fact contains 6,696 PM2.5 reanalysis rows but uses P00_08 / P08_16 / P16_24 windows, not the product's three Cairo-local windows. No PM10 concentration column was found among the 16 registered default-schema tables. The 48-hour view contains AQI subindices, with 46 forecast hours per governorate and zero response-bound run-metadata rows; it is not a five-day PM concentration source.

The local 81,120-row research dataset was independently re-read and validated; all hashes and cohort invariants passed. It remains a research/emulation cohort with zero availability-verified, PIT-eligible, or operationally eligible rows. See `docs/reports/EAQI_STEP2_FINALIZATION_2026-12-10.md` and its JSON companion for the complete final evidence and status.
