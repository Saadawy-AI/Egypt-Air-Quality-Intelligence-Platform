# CAMS EAC4 Additional Variables — Final 2024–2025 Qualification

**Review date:** 2026-12-09
**Status:** Research staging only. No ML-training, Bronze/Gold publication, production inference, or scheduling approval is granted.

## 1. Executive result

The 2024 and 2025 additional-variable cohorts are present locally and in Azure Data Lake Research. Both annual model-level-60 gas cohorts are validated; the earlier annual-readiness report's statement that the 2024 gas output was still unverified is superseded by this review.

The governorate aggregation outputs for both years were generated and their manifests report complete spatial coverage across all 27 governorates, zero duplicate governorate/timestamp keys, and explicit complete/incomplete period counts.

## 2. Source cohort validation

| Cohort | Variables | Native timestamps | Expected | Missing | Validation |
|---|---|---:|---:|---:|---|
| 2024 single-level | PM1, T2m, D2m, U10, V10, MSL, Dust AOD550, Total AOD550 | 2,928 | 2,928 | 0 | 12/12 monthly files passed |
| 2025 single-level | Same 8 variables | 2,920 | 2,920 | 0 | Passed |
| 2024 model level 60 | CO, NO2, NO, O3, SO2 | 2,928 | 2,928 | 0 | Passed |
| 2025 model level 60 | Same 5 gases | 2,920 | 2,920 | 0 | Passed |

Each annual gas variable has finite values for every expected grid/time cell (737,856 in 2024; 735,840 in 2025), on a 14 × 18 grid at 0.75° resolution. The gas source manifests record the expected 3-hourly cadence, no duplicate timestamps, model level 60, and units of kg/kg.

## 3. Governorate aggregation validation

Spatial mapping: `cams_eac4_gov_area_weighted_v1`; timezone: `Africa/Cairo`; native cadence: 3-hourly UTC.

| Year / group | Governorate-timestamp rows per variable | Period groups per variable | Complete period groups | Incomplete period groups | Spatial coverage |
|---|---:|---:|---:|---:|---|
| 2024 single-level (8 variables) | 79,056 | 29,646 | 29,619 | 27 | ~100% |
| 2024 gases (5 variables) | 79,056 | 29,646 | 29,619 | 27 | ~100% |
| 2025 single-level (8 variables) | 78,840 | 29,565 | 29,538 | 27 | ~100% |
| 2025 gases (5 variables) | 78,840 | 29,565 | 29,538 | 27 | ~100% |

Aggregation-level duplicate governorate/timestamp counts are zero. Coverage min/max in the manifests are 0.999999999999987 to 1.0000000000000064 (floating-point representation around 1.0).

The 27 incomplete period groups per variable in each year correspond to the 31 December evening/night boundary, which requires samples from the following year. These groups remain explicitly incomplete; they were not imputed or silently marked complete.

Aggregate parquet row totals:
- 2024 single-level: 632,448 3-hourly rows; 237,168 period rows (236,952 complete; 216 incomplete across 8 variables).
- 2024 gases: 395,280 3-hourly rows; 148,230 period rows (148,095 complete; 135 incomplete across 5 variables).
- 2025 single-level: 630,720 3-hourly rows; 236,520 period rows (236,304 complete; 216 incomplete across 8 variables).
- 2025 gases: 394,200 3-hourly rows; 147,825 period rows (147,690 complete; 135 incomplete across 5 variables).

## 4. Azure Data Lake confirmation

Filesystem: `research`
Prefix: `eaqi/research/cams-eac4/`

The post-upload Azure inventory command succeeded. At that snapshot it listed 193 non-directory files totalling 218,361,507 bytes: 104 paths tagged `year=2024` and 89 tagged `year=2025`.

Confirmed for both years:
- Source PM2.5 and PM10 cohorts.
- Source additional single-level and model-level-60 gas cohorts.
- Derived governorate PM2.5 and PM10 cohorts.
- Derived additional-variable 3-hourly and three-period parquet files.
- Year-specific additional-variable aggregation manifests.

For each year, the additional-variable derived outputs are:
- `single_governorate_3hourly.parquet`
- `single_governorate_3period.parquet`
- `gases_governorate_3hourly.parquet`
- `gases_governorate_3period.parquet`
- `aggregation_manifest.json`

All five 2025 upload commands returned exit code 0, and the subsequent Azure listing showed all five destination objects with non-zero content lengths. The inventory confirmed object presence and sizes; a remote-vs-local SHA-256 download comparison was not performed.

## 5. Scientific constraints and unresolved gates

1. EAC4 is atmospheric composition reanalysis, not ground-monitor observations and not an operational forecast.
2. Model-level-60 gases are mass mixing ratios (kg/kg), not surface concentrations. Do not present them as near-surface pollutant concentrations without a defensible vertical conversion method.
3. Weather, PM1 and aerosol optical-depth variables are covariates, not PM2.5/PM10 ground-truth targets.
4. Feature admissibility must be based on point-in-time availability at the forecast issue time. Reanalysis fields that include future information relative to issue time must be excluded from operational forecast features.
5. The year-end incomplete night periods must remain excluded from complete-period training/evaluation unless a documented adjacent-year boundary policy is applied.
6. An observation-based target cohort and rolling-origin evaluation plan are still required before claiming real-world forecast skill.
7. Resolve the pollutant-specific health/AQI standard and averaging windows before deriving health-risk categories.

## 6. Change boundary

All artifacts remain in Research/Staging. No production tables, Gold datasets, model registry, ML DAG, schedules, checkpoints, credentials, or GitHub remote state were modified. No model was trained or registered.

## 7. Source artifacts

- `data/staging/research/cams_eac4_additional_gases_annual_2024/manifest.json`
- `data/staging/research/cams_eac4_additional_gases_annual_2025/manifest.json`
- `data/staging/research/cams_eac4_additional_governorate_aggregation_2024_2025/2024/aggregation_manifest.json`
- `data/staging/research/cams_eac4_additional_governorate_aggregation_2024_2025/2025/aggregation_manifest.json`
- `data/staging/research/cams_eac4_additional_variables_manifest_audit_2024_2025.json` (historical audit; it predates 2024 gas validation and should not be treated as the latest consolidated status)
