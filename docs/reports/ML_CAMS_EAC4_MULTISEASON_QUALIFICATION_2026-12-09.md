# CAMS EAC4 Four-Season Qualification Sample — 2026-12-09

## Executive result

**SUCCESS — four representative 2025 months downloaded, integrity-checked, spatially aggregated to all 27 governorates, and reconstructed into the three local product periods.**

This is a seasonal source-qualification sample, not a complete continuous year, not observational ground truth, and not an approved training dataset.

## 1. Extraction scope

- Provider: Copernicus Atmosphere Data Store (ADS)
- Dataset: `cams-global-reanalysis-eac4`
- Variable: PM2.5 (`pm2p5`)
- Months: January, April, July and October 2025
- Native cadence: 3-hourly UTC
- Grid: 0.75°; 14 × 18 cells over Egypt bounds
- Requested times per UTC day: 00, 03, 06, 09, 12, 15, 18, 21
- Format: NetCDF in ZIP archives
- Authentication: existing Databricks Key Vault-backed secret scope, consumed in process memory only; secret value was not logged or persisted.

## 2. Download and source-file validation

| Month | Native timestamps | Grid-time values | Missing timestamps | Missing grid values | ZIP + NetCDF |
|---|---:|---:|---:|---:|---:|
| 2025-01 | 248 | 62,496 | 0 | 0 | 404,527 B |
| 2025-04 | 240 | 60,480 | 0 | 0 | 389,312 B |
| 2025-07 | 248 | 62,496 | 0 | 0 | 392,132 B |
| 2025-10 | 248 | 62,496 | 0 | 0 | 404,317 B |
| **Total** | **984** | **247,968** | **0** | **0** | **1,590,288 B** |

All four ZIP archives passed integrity checks and contained one NetCDF member each. All NetCDF files opened successfully. The expected timestamps were present exactly once per month. Source units were `kg m**-3`; conversion to µg/m³ used ×1,000,000,000.

Grid-level PM2.5 summary (all requested grid-time values, not governorate observations):
- January: min 0.0000, mean 35.7774, max 510.4937 µg/m³
- April: min 0.0000, mean 44.6023, max 741.0222 µg/m³
- July: min 0.0000, mean 31.2891, max 213.8567 µg/m³
- October: min 0.0000, mean 35.7665, max 352.4483 µg/m³

Large grid-level maxima are retained and flagged for later source/physical-plausibility review; no arbitrary clipping or filtering was applied.

## 3. Spatial reconstruction

Used the existing `cams_eac4_gov_area_weighted_v1` mapping based on validated 2017 CAPMAS boundaries.

- 339 governorate/grid intersection weights
- 27 governorates
- 206 unique mapped grid cells
- Exact latitude/longitude join; no nearest-neighbour mapping or interpolation
- Each governorate's area weights sum to 1 within 1e-8
- 984 × 339 = 333,576 governorate/grid mapping matches across all months
- 26,568 governorate × native-timestamp rows
- 0 duplicate governorate/timestamp rows
- Spatial coverage ratio remained 1.0 within floating-point tolerance for all records

The resulting monthly governorate/timestamp and period CSVs are research-only derivatives.

## 4. Three-period reconstruction and DST handling

All UTC timestamps were converted using the IANA `Africa/Cairo` timezone. Period intervals are interpreted as timezone-aware local boundaries, then converted back to UTC to determine the expected native 3-hour timestamps.

| Period | Local interval | Expected sample count |
|---|---|---:|
| Morning | 06:00–12:00 | 2 |
| Midday | 12:00–18:00 | 2 |
| Evening/Night | 18:00–06:00 next day | Derived from actual UTC interval and 3-hour cadence |

**Important DST correction:** Evening/Night must not be hard-coded to four samples. A normal night has four native samples; the 2025 spring-forward transition night has three, and the fall-back transition night has five. The expected count is derived from the timezone-aware local interval and the UTC source cadence. This prevents false missingness or false completeness on DST transitions.

Aggregate results:

- 10,125 governorate-period groups evaluated
- 9,855 strictly complete groups
- 270 incomplete groups (2.67%)
- Complete: Morning 3,321; Midday 3,321; Evening/Night 3,213
- Incomplete: Morning 54; Midday 54; Evening/Night 162
- Complete period targets: 9,855; null targets among complete rows: 0
- Negative complete governorate-period PM2.5 values: 0

All incomplete groups are explained by month-window edges: source windows start/end at UTC month boundaries while local product periods can cross those boundaries. The two DST transition nights are correctly represented with 3 and 5 expected native samples and are not treated as missing merely because they differ from four.

Distribution of complete governorate-period PM2.5 values (µg/m³):
- Minimum: 0.7593
- 1st percentile: 5.9069
- 5th percentile: 11.3892
- Median: 34.5430
- 95th percentile: 102.6494
- 99th percentile: 192.8687
- Maximum: 340.5874

These are reanalysis-derived area-weighted governorate period means, not monitor observations, AQI values, or health categories.

## 5. Research artifacts

Root:

`data/staging/research/cams_eac4_multiseason_2025/`

Contains:
- Four month folders, each with ZIP, NetCDF, and per-month manifest
- Per-month `governorate_pm25_3hourly.csv`
- Per-month `governorate_pm25_3period.csv`
- Per-month `spatial_period_audit.json`
- Root `manifest.json` with request provenance, timestamps, dimensions and SHA-256 hashes
- `governorate_pm25_3hourly_all_months.csv`
- `governorate_pm25_3period_all_months.csv`
- `spatial_period_multiseason_audit.json`

Reproducible scripts:
- `scripts/run_cams_eac4_multiseason_research.py`
- `ml/evaluation/audit_cams_eac4_multiseason_periods.py`

## 6. Interpretation and remaining blockers

1. ADS access and four seasonal PM2.5 extraction requests are confirmed.
2. The existing 27-governorate spatial mapping works against the requested EAC4 grid and produces complete spatial coverage for these months.
3. The local three-period aggregation is now DST-aware and enforces complete native-sample coverage.
4. Four sampled months are not a continuous historical time series. They are insufficient by themselves for final model training qualification, rolling-origin validation, or seasonal robustness claims.
5. EAC4 is atmospheric reanalysis, not a ground-monitor observation dataset or operational forecast.
6. PM10 remains unqualified and is still a required product target. It must be sourced independently; do not infer it from PM2.5.
7. CAMS EAC4 grid maxima and tails require documented plausibility review, not automatic clipping.
8. OpenAQ observations remain Cairo-only in the current qualified evidence and cannot support a nationwide ground-truth accuracy claim.

## 7. Safety and change record

- All downloads and derived outputs are under Research/Staging.
- No Bronze, Silver, Gold or production publication.
- No model training, model registration, or production inference.
- No Databricks Jobs, schedules, checkpoints, tables, volumes, credentials or scopes modified.
- No Git commit or push.


## Subsequent PM10 qualification update

PM10 was subsequently qualified as a separate EAC4 variable and four-month Research/Staging cohort. See ML_CAMS_EAC4_PM10_MULTISEASON_QUALIFICATION_2026-12-09.md. The earlier statement that PM10 remained unqualified referred to the PM2.5-only extraction at the time this report was written; it is superseded by the separate PM10 pilot, multi-season extraction and paired consistency audit. Neither pollutant is approved for training yet.
