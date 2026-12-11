# EAQI — Step 2 Finalization and Databricks SQL Verification

**Date:** 10 December 2026
**Scope:** Five-day, 26-governorate, three-period PM2.5 / PM10 training-data preparation.

## Final decision

**Step 2 is complete as a reproducible research/emulation dataset. It is not complete as an operational training dataset.** The research cohort is now revalidated from the actual Parquet file and its hashes. Live read-only Databricks SQL confirms that the workspace does not contain the required PM2.5 + PM10 concentration history at the requested temporal grain or a five-day forecast target source.

This is a source-availability limit, not a remaining code-build task. Promoting the research cohort to operational training would mislabel CAMS EAC4 reanalysis as observed pollution and would ignore missing point-in-time availability evidence.

## 1. Local research cohort — final validation passed

Dataset:
`data/staging/research/eaqi_five_day_26gov_noaa_gfs_eac4_emulation_v1/`

| Check | Verified result |
|---|---:|
| Parquet rows | 81,120 |
| Governorates | 26 (Damietta excluded) |
| Historical issue origins | 104 |
| Rows per issue origin | 780 |
| PM2.5 / PM10 | 40,560 rows each |
| Morning / Midday / Evening-night | 27,040 rows each |
| Train / validation / test | 56,160 / 12,480 / 12,480 |
| Origins by split | 72 / 16 / 16 |
| Forecast lead range | 9–138 hours |
| Duplicate issue/date/period/governorate/pollutant grains | 0 |
| Missing or non-finite feature/target values | 0 |
| Missing native target samples | 0 |
| Availability-verified rows | 0 |
| Point-in-time eligible rows | 0 |
| Operationally eligible rows | 0 |

The validation re-read the Parquet, recalculated the file hashes, checked full 26 × 5 × 3 × 2 coverage for every origin, verified split isolation, checked finite/non-negative targets, and confirmed that the availability and eligibility fields remain correctly unqualified.

**Dataset snapshot ID:** `b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2`
**Parquet SHA-256:** `0489ac55209c6cd03259300913801801a1a12eaf405f884d8e78ebffc942d36a`
**Manifest SHA-256:** `80c99f7bb1f5cd0a6c9e4a2b336824d001604e7a937fd3448160edb21bf70755`
**Profile SHA-256:** `da29864dadc8e0b5bddee300049bacea5334af8304624fde6e97c9e417792365`

### Semantics

- Features: archived NOAA GFS 0.25° forecast weather fields.
- Targets: CAMS EAC4 modeled reanalysis PM2.5 / PM10 period means.
- These targets are not station observations or regulatory ground truth.
- Historical GFS publication/availability time is not verified for the archived issue cycles.
- The derived dataset's `training_approved` and `operational_forecast_eligible` flags correctly remain false.
- No interpolation, imputation, cross-pollutant substitution, or spatial substitution was used.

## 2. Databricks CLI and live SQL audit

Databricks CLI **v1.30.0** authenticated successfully through the existing `EAQI-READONLY` profile. After the user's explicit authorization, the Serverless Starter Warehouse was started temporarily for nine successful SELECT-only SQL statements. The warehouse was then stopped and confirmed in **STOPPED** state.

No Databricks Job ran, no cluster was started, and no table, schema, view, volume, or data record was written or modified. Serverless warehouse use may incur usage charges; no cost estimate is asserted here.

### Live SQL findings

| Databricks object | Read-only finding | Consequence |
|---|---|---|
| `eaqi_dim_metric` + `eaqi_dim_data_source` | Only registered concentration metric is PM2.5; source is Open-Meteo / CAMS Global model output | No registered PM10 concentration metric in the default schema |
| `eaqi_fact_governorate_air_quality_monthly` | 324 rows, 27 governorates, 12 monthly keys from 2025-12 through 2026-11; PM2.5 only | Monthly grain cannot supply the three requested periods |
| `eaqi_fact_governorate_pm25_reanalysis_3hourly` | 6,696 PM2.5 rows across 27 governorates; period codes are P00_08, P08_16, P16_24; January 2024 coverage in this table; no null or negative PM2.5 values | EAC4 reanalysis only, PM2.5 only, and its 8-hour windows do not match the product's Cairo-local 06–12 / 12–18 / 18–06 periods |
| All 16 registered default-schema tables | No PM10 concentration column found; PM10 fields are AQI subindices | AQI subindices must not be treated as concentration targets |
| `eaqi_vw_governorate_aqi_forecast_48h` | 1,242 rows = 27 governorates × 46 forecast hours; horizon 1–46 hours; valid-time tail 2026-12-10 02:00Z to 2026-12-11 23:00Z | Not a five-day PM concentration forecast; only 46 hours are present |
| Forecast-vintage lineage | 0 rows had response-bound provider model/run metadata | Run metadata is not sufficiently bound to each exact response for PIT training |

The hourly AQI fact table also has current and forecast records for 27 governorates, but the PM2.5 and PM10 fields are pollutant AQI subindices, not PM concentrations. Its provider metadata binding status is not response-bound.

## 3. Why the operational dataset remains blocked

The current workspace and approved local archives do not provide the complete joint evidence needed for operational training:

1. PM10 concentration labels are absent from the registered Databricks concentration tables.
2. Databricks' PM2.5 reanalysis period windows do not match the required three Cairo-local periods.
3. The Databricks forecast view is an AQI product with only 46 forecast hours, not a five-day PM2.5 / PM10 concentration feed.
4. The local five-day research cohort has no verified provider-availability timestamps; all 81,120 rows are therefore excluded from point-in-time and operational eligibility.
5. No CHMESR / EEAA measurement file, station dictionary, calibration evidence, and QA package was present in the project workspace at this audit. The user's permission confirmation is retained, but it is not itself the missing measurement dataset.

## 4. Step 2 status

| Deliverable | Status |
|---|---|
| Five-day / 26-governorate / 3-period research dataset built | **COMPLETE** |
| Separate PM2.5 and PM10 research targets | **COMPLETE** |
| Chronological train / validation / test split | **COMPLETE** |
| Dataset profile, manifest and file hashes | **COMPLETE** |
| Parquet integrity and full-grid validation | **PASSED** |
| Live Databricks source inventory and SQL validation | **COMPLETE** |
| Operational PM2.5 + PM10 dataset | **BLOCKED — source evidence absent** |
| Operational point-in-time qualification | **BLOCKED — availability evidence absent** |
| Derived snapshot release approval | **NOT GRANTED** |
| Operational training or deployment | **NOT STARTED** |

The research dataset is ready for separately approved research experiments whose outputs must be labelled as emulation of CAMS EAC4. It must not be presented as measured Egyptian air quality or as an operational five-day forecast.

## 5. Files produced or updated

- `docs/reports/EAQI_STEP2_FINALIZATION_2026-12-10.md` — this report.
- `docs/reports/EAQI_STEP2_FINALIZATION_2026-12-10.json` — machine-readable audit and validation result.
- `data/staging/research/eaqi_five_day_26gov_noaa_gfs_eac4_emulation_v1/` — immutable research cohort and manifest.

No Git staging, commit, or push was performed. Existing modifications, backups, and unrelated research artifacts were preserved.
