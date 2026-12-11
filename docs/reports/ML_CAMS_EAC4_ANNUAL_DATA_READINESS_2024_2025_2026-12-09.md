# CAMS EAC4 Annual Data Readiness — 2024–2025
**Review date:** 2026-12-09
**Status:** Research staging only — not approved for ML training, Bronze/Gold publication, or production.

## 1. Annual PM2.5 / PM10 period datasets

| Cohort | Paired period rows | Complete paired periods | Incomplete | Completeness mismatches | PM10 < PM2.5 |
|---|---:|---:|---:|---:|---:|
| 2024 leap-corrected | 29,646 | 29,619 | 27 | 0 | 0 |
| 2025 full-year | 29,565 | 29,538 | 27 | 0 | 0 |

Both incomplete sets consist of the 27 governorates' 31 December evening/night period, whose interval requires samples from 1 January of the following year. The 2024 leap-day patch restored all February 29 periods.

Cross-pollutant checks are internal consistency checks on the same reanalysis product, not independent validation. PM10/PM2.5 median ratios were 1.4434 in 2024 and 1.4506 in 2025. No paired complete period had PM10 below PM2.5.

Audit artifacts:
- `data/staging/research/cams_eac4_2024_leap_corrected_cross_pollutant_audit.json`
- `data/staging/research/cams_eac4_2025_full_year_cross_pollutant_audit.json`

## 2. Additional variables

| Cohort | Variables | Native timestamps | Validation |
|---|---|---:|---|
| 2024 single-level (monthly files) | PM1, T2m, D2m, U10, V10, MSLP, Dust AOD550, Total AOD550 | 2,928 / 2,928 | 12/12 months passed |
| 2025 single-level (one annual request) | Same 8 variables | 2,920 / 2,920 | Passed |
| 2025 model-level-60 gases (one annual request) | CO, NO2, NO, O3, SO2 | 2,920 / 2,920 | Passed |
| 2024 model-level-60 gases (one annual request) | CO, NO2, NO, O3, SO2 | 2,928 expected | Request started; output not yet verified |

2025 annual variable manifests confirm all grid values finite at the expected dimensions. The 2024 single-level manifest confirms 12 months, all expected timestamps, no missing timestamps and no duplicates.

Audit artifact:
- `data/staging/research/cams_eac4_additional_variables_manifest_audit_2024_2025.json`

## 3. Scientific and lineage constraints

- EAC4 is atmospheric composition reanalysis; it is not a ground-monitor observation dataset and not an operational forecast product.
- Model-level-60 trace gases are mixing ratios (kg/kg), not near-surface concentration observations. They must not be presented as surface pollutant concentrations without a defensible vertical conversion methodology.
- Keep EAC4, CAMS Global Analysis, and OpenAQ cohorts separately identified. Do not silently pool them as interchangeable labels or ground truth.
- Preserve native 3-hour cadence and document any period aggregation. Do not create artificial independent hourly labels by interpolation.
- Period completeness remains strict: all expected native samples, no duplicates, no nulls, no filling/interpolation.
- The 2024 and 2025 year-end night groups should be completed only by an explicitly defined adjacent-year boundary policy; do not silently label them complete.
- No model training, model registration, Gold publication, production scheduling, or Databricks state change was performed as part of this review.

## 4. Next gates before ML dataset construction

1. Verify the 2024 annual gases ADS request completes and validate its manifest, dimensions, timestamp cadence, level, units, and finite values.
2. Perform spatial aggregation and governorate-level coverage audits for the additional variables; current manifest validation is grid-level and does not establish complete governorate-period coverage.
3. Define admissible feature roles and point-in-time availability for weather, aerosols, and gas fields. Exclude variables whose forecast-time availability cannot be demonstrated.
4. Establish an observation-based target cohort and rolling-origin evaluation plan. EAC4 can support reanalysis-derived research labels/features but cannot by itself establish real-world forecast skill.
5. Resolve pollutant-specific health/AQI standard and averaging windows before deriving any risk category.
6. Only after these gates, prepare a versioned research dataset; training still requires explicit authorization.

## 5. Execution boundary

All artifacts referenced here remain under research staging or documentation. No production tables, Gold datasets, model registry, ML DAG configuration, or GitHub remote state were changed.
