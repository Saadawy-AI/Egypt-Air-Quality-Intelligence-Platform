# EAQI Current Five-Day PM and Daily AQI Research Run

**Run date:** 10 December 2026 (UTC)
**Target window:** 11–15 December 2026 (Africa/Cairo)
**Run status:** `SUCCESS_RESEARCH_EMULATION_ONLY`
**Operational release:** BLOCKED / NOT APPROVED

## 1. Execution summary

Fetched and decoded a current NOAA/NCEP GFS 0.25-degree forecast cycle and ran the existing approved EAQI five-day research model pair.

| Item | Result |
|---|---:|
| GFS initialization | 10 Dec 2026, 00Z |
| Target dates | 11–15 Dec 2026 Cairo-local |
| Governorates | 26 (Damietta excluded) |
| Periods | Morning 06–12, Midday 12–18, Evening/Night 18–06 |
| Forecast leads | 30–138 hours |
| Raw GFS GRIB2 files | 15 |
| Governorate-period feature rows | 390 |
| PM prediction rows | 780 |
| Daily 24-hour AQI rows | 130 |

The NOAA GRIB Filter responses returned HTTP 200 and were decoded as GRIB edition 2. Each selected subset contained the three required fields: 2-metre temperature (K), 10-metre U wind (m/s), and 10-metre V wind (m/s). The script verified each message's run initialization, forecast lead, valid time, grid, level and units before spatial aggregation.

### Cycle selection

The newer 18Z cycle was probed first, but its far-horizon file required by the complete five-day window was not yet available (HTTP 404). The runner rejected that incomplete cycle and selected the 00Z run. The selected 00Z hour is represented in the historical training cohort and its forecast output covered the full required horizon through 138 hours.

## 2. Model outputs

The already-trained, separately approved research models were used without retraining or tuning.

| Pollutant | Prediction rows | Minimum | Mean | Maximum |
|---|---:|---:|---:|---:|
| PM2.5 | 390 | 9.07 | 54.75 | 212.84 |
| PM10 | 390 | 17.16 | 78.70 | 293.89 |

Concentrations are in µg/m³. These are estimates of the CAMS EAC4 modeled-reanalysis target semantics learned by the research model; they are not station-measured Egyptian concentrations and are not operationally validated pollution forecasts.

## 3. Daily AQI derivation

Produced 130 rows: one daily AQI per each of 26 governorates for each of the five forecast dates.

The AQI was calculated from the PM predictions using the complete 24-hour weighted daily mean:

`(6 × Morning + 6 × Midday + 12 × Evening/Night) / 24`

Both PM2.5 and PM10 sub-indices were calculated using the US EPA 2024 24-hour PM breakpoints; the larger sub-index determines the daily overall AQI and dominant pollutant.

| Daily AQI check | Result |
|---|---:|
| Minimum | 56 |
| Maximum | 240 |
| Moderate | 26 rows |
| Unhealthy for Sensitive Groups | 58 rows |
| Unhealthy | 36 rows |
| Very Unhealthy | 10 rows |

These AQI rows are a research derivation under `US_EPA_AQI_2024_PM_BREAKPOINTS`. They are not an Egyptian national AQI declaration, official health alert, or observation-based exposure assessment.

## 4. Source lineage and integrity

- 15 raw GFS GRIB2 subsets retained under `raw_grib/`.
- Every subset has a JSON sidecar retaining request parameters/URL, HTTP status/headers, local retrieval time, source file identity, model initialization, valid time, lead, variable/level/unit metadata, byte count and SHA-256.
- All 15 raw GRIB2 file hashes were recomputed and matched their sidecars.
- Forecast run, lead and valid time were decoded from GRIB metadata rather than inferred from filenames alone.
- The immutable batch manifest was verified against its SHA-256 sidecar.
- No missing PM concentration was filled or interpolated.

**Important lineage limitation:** the provider's original publication/availability timestamp was not proven. Response retrieval time and the HTTP Date header were preserved but were not substituted for provider availability. The run therefore remains point-in-time ineligible.

## 5. Output files

Run directory:

`data/processed/current_research_forecasts/eaqi_20261211_5day_gfs_20261210T0000Z/`

- `current_noaa_gfs_model_features.csv` — 390 GFS-derived feature rows.
- `pm25_pm10_five_day_research_predictions.csv` — 780 PM2.5/PM10 estimates.
- `daily_aqi_research_24h.csv` — 130 daily AQI derivations.
- `raw_grib/` — 15 downloaded GFS subsets and 15 lineage sidecars.
- `run_manifest.json` — run metadata, lineage, model identity, coverage and limitations.
- `run_manifest.sha256` — immutable manifest digest.

Manifest SHA-256: `83c69aa17a82ea0fcd47965c108dbe1c4df3427028c3e52e4620558129ddc46c`.

Reproducible runner:
`scripts/run_current_eaqi_five_day_research_forecast.py`

Runtime decoder dependency:
`requirements-noaa-gfs.txt` (`eccodes==2.50.1`).

## 6. Verification

Post-run integrity checks passed:
- 15 raw files and sidecar SHA-256 matches.
- 390 unique governorate/date/period feature combinations.
- 780 unique governorate/date/period/pollutant prediction combinations.
- 130 unique governorate/date AQI combinations.
- All 26 configured governorate codes and all five Cairo-local dates are present.
- Both pollutants are present with finite, non-negative predictions.
- Every AQI row has a complete 24-hour PM2.5/PM10 basis.
- Run manifest SHA-256 matches its sidecar.

Focused tests after the final runner update: **13 passed**. Ruff and Python compile checks passed.

## 7. Release boundary

The model's frozen training targets are CAMS EAC4 modeled reanalysis values, not independent station observations. The historic GFS issue-hour distribution is 103 × 00Z and 1 × 18Z; this run used a supported 00Z issue hour. Despite the current GFS predictor data, the model has not been validated against ground-station measurements, and provider availability is still unverified.

Accordingly:
- `provider_availability_verified = false`
- `point_in_time_eligible = false`
- `operational_forecast_eligible = false`
- `official_egypt_aqi = false`
- `production_release_approved = false`

No CHMESR/EEAA station data was used. No Azure/Databricks job, paid cloud compute, model registry, Forecast Gold publication, deployment, scheduled inference, Git commit or push was run.

## 8. Final repository verification

- Full repository unit suite: **666 passed, 13 skipped**.
- Skips are the existing Spark-container and PostgreSQL integration tests requiring their dedicated runtimes.
- One non-blocking Joblib warning was emitted because Windows physical-core detection fell back to logical-core count.
- Ruff: passed for the new current-run builder and its tests.
- Python compile checks: passed.
- `git diff --check`: passed; existing line-ending normalization warnings only.
