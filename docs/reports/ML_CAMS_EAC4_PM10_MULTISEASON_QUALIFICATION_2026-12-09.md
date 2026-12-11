# CAMS EAC4 PM10 Seasonal Qualification — 2026-12-09

## Executive result

**SUCCESS — PM10 is available as a native EAC4 variable, the one-day ADS pilot passed, and four representative 2025 months were downloaded and spatially/temporally reconstructed for all 27 governorates.**

The official ADS catalogue lists “Particulate matter d < 10 µm (PM10)” in kg m⁻³. ECMWF's EAC4 parameter listing identifies its ADS request name as `particulate_matter_10um`, short name `pm10`, parameter 74.210. citeturn503079search0turn503079search2

## 1. One-day PM10 pilot

- Dataset: `cams-global-reanalysis-eac4`
- Requested ADS variable: `particulate_matter_10um`
- NetCDF variable: `pm10`
- Source unit: `kg m**-3`
- Derived unit: µg/m³ (× 1,000,000,000)
- Date: 2025-01-15 UTC
- Native timestamps: 8/8, 3-hourly
- Grid: 14 × 18, 2,016 values
- Missing or duplicate timestamps: 0
- Missing grid values: 0
- ZIP and NetCDF integrity: passed

The isolated one-day spatial/period reconstruction produced:
- 27 governorates
- 216 governorate/timestamp rows
- 108 governorate-period groups
- 54 complete groups (27 Morning + 27 Midday)
- 54 incomplete overnight edge groups, correctly assigned null period means
- Full mapped spatial coverage within floating-point tolerance

## 2. Four-season PM10 extraction

Months downloaded independently: January, April, July and October 2025.

| Month | Native timestamps | Grid-time values | Missing timestamps | Missing grid values | ZIP + NetCDF |
|---|---:|---:|---:|---:|---:|
| 2025-01 | 248 | 62,496 | 0 | 0 | 406,495 B |
| 2025-04 | 240 | 60,480 | 0 | 0 | 391,982 B |
| 2025-07 | 248 | 62,496 | 0 | 0 | 397,157 B |
| 2025-10 | 248 | 62,496 | 0 | 0 | 408,405 B |
| **Total** | **984** | **247,968** | **0** | **0** | **1,604,039 B** |

All files passed ZIP and NetCDF validation. Each month contains the exact expected 3-hourly timestamps and no missing grid-time values.

Grid-level PM10 summary (not governorate averages or observations):
- January: min 0.0000, mean 55.3810, max 724.2361 µg/m³
- April: min 0.0000, mean 78.7870, max 1,705.6909 µg/m³
- July: min 0.0000, mean 51.7311, max 410.1738 µg/m³
- October: min 0.0000, mean 58.9712, max 561.0473 µg/m³

The large grid-level maxima are retained for traceability and require source/physical-plausibility review; no clipping or arbitrary filtering was applied.

## 3. Spatial and period reconstruction

Used the same validated `cams_eac4_gov_area_weighted_v1` mapping as PM2.5:
- 339 governorate/grid intersection weights
- 27 governorates
- Exact coordinate matching
- 26,568 governorate × native-timestamp rows
- Zero duplicate governorate/timestamp keys
- Full spatial coverage within floating-point tolerance

The DST-aware period reconstruction produced:
- 10,125 governorate-period groups
- 9,855 complete groups
- 270 incomplete month-edge groups
- Complete: Morning 3,321; Midday 3,321; Evening/Night 3,213
- Incomplete means are null; no partial-period averages were promoted to labels.
- Overnight expected samples are dynamically derived from the timezone-aware interval and UTC 3-hour cadence (3, 4 or 5 across DST transitions).

## 4. PM2.5 / PM10 cross-pollutant consistency

Joined the two independently extracted pollutant cohorts on:
`source_month × governorate_code × period_start_date × period`.

- Paired complete period rows: 9,855
- Completeness mismatches between PM2.5 and PM10: 0
- PM10 < PM2.5 violations: 0
- PM10 / PM2.5 median ratio: 1.4456

This is a useful internal consistency check because PM10 includes the PM2.5 particle-size fraction. It is **not** an independent accuracy validation and does not establish agreement with surface monitors.

## 5. Research artifacts

PM10 one-day pilot:

`data/staging/research/cams_eac4_pm10_pilot_20250115_egypt/`

PM10 four-season sample:

`data/staging/research/cams_eac4_pm10_multiseason_2025/`

The latter contains four monthly ZIP/NetCDF pairs and manifests, monthly governorate-level CSVs, consolidated 3-hourly and three-period CSVs, and a machine-readable spatial/period audit.

Reproducible scripts:
- `scripts/run_cams_eac4_pm10_research_pilot.py`
- `scripts/run_cams_eac4_pm10_multiseason_research.py`
- `ml/evaluation/audit_ads_eac4_pm10_spatial_period_pilot.py`
- `ml/evaluation/audit_cams_eac4_pm10_multiseason_periods.py`

## 6. Qualification status

PM10 is no longer an unresolved variable-availability blocker for CAMS EAC4. The ADS variable exists, is retrievable, decodes to a NetCDF `pm10` field with expected units, and supports the same spatial and temporal pipeline as PM2.5.

However, neither pollutant is yet approved for model training. Remaining qualification work includes:
1. Continuous historical coverage, not just four non-contiguous representative months.
2. Source plausibility/outlier review and comparison with independent station observations where available.
3. Evaluation of EAC4 spatial representativeness at the 0.75° grid scale, especially smaller governorates.
4. Point-in-time forecast feature vintages and independent rolling-origin validation.
5. Confirmation that the chosen health/AQI standard is compatible with the target aggregation and averaging windows.

EAC4 remains reanalysis, not ground-monitor observations or an operational forecast. Do not claim nationwide ground-truth accuracy from these files.

## 7. Safety and change record

- Research/Staging only; no Bronze, Silver, Gold or production publication.
- No model training, registration, inference scheduling or production changes.
- No Databricks Jobs, schedules, checkpoints, tables, volumes, credentials or scopes modified.
- No Git commit or push.


## Reproducible paired consistency audit

The paired PM2.5/PM10 check is reproducible with ml/evaluation/audit_cams_eac4_cross_pollutant_consistency.py. Its machine-readable result is data/staging/research/cams_eac4_pm25_pm10_cross_pollutant_audit.json.
