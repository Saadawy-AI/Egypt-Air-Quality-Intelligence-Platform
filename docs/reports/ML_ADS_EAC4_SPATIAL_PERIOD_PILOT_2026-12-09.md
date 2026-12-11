# CAMS EAC4 Spatial and Three-Period Pilot — 2026-12-09

## Outcome

**SUCCESS — exact grid alignment, area-weighted aggregation, and local-period completeness audit passed for the one-day ADS sample.**

Input is the validated 2025-01-15 EAC4 PM2.5 NetCDF stored in the isolated research staging folder. This derivation is read-only with respect to platform data layers.

## Spatial validation

- Existing reference mapping: `cams_eac4_gov_area_weighted_v1`
- Reference: 2017 validated CAPMAS governorate boundaries
- Method: exact latitude/longitude coordinate join; area-weighted polygon-intersection weights
- Mapping rows: 339
- Governorates: 27
- Unique mapped grid cells: 206
- Source grid-time rows: 2,016 (8 × 14 × 18)
- Joined mapping rows: 2,712 (8 × 339)
- Governorate × timestamp outputs: 216 (27 × 8)
- Duplicate governorate/timestamp rows: 0
- Missing PM2.5 values after join: 0
- Per-governorate area weights sum to 1 within 1e-8 tolerance
- Spatial coverage ratio range: 0.999999999999987–1.0000000000000064 (floating-point representation of 1.0)

All 27 governorates have full mapped spatial coverage for the downloaded grid. The coordinate join was exact; no nearest-neighbour matching, interpolation, or spatial extrapolation was used.

## Three-period aggregation

All timestamps were converted from UTC to `Africa/Cairo` before period assignment.

| Product period | Local definition | Expected native samples | Complete governorate groups |
|---|---|---:|---:|
| Morning | 06:00–12:00 | 2 | 27 / 27 |
| Midday | 12:00–18:00 | 2 | 27 / 27 |
| Evening/Night | 18:00–06:00 next day | 4 | 0 / 54 |

- Total governorate-period groups: 108
- Complete groups: 54
- Incomplete groups: 54
- Incomplete groups are only the two overnight boundary periods: start dates 2025-01-14 and 2025-01-15.
- Each incomplete night contains only 2 of 4 expected samples because the request intentionally covered one UTC day.
- Strict completeness is enforced: incomplete period means are null, not silently averaged from partial coverage.
- 00:00–06:00 local samples are assigned to the previous local date's overnight period.

This boundary result is expected and demonstrates that the period logic does not mislabel truncated nights as complete.

## Research artifacts

Under `data/staging/research/cams_eac4_ads_pilot_20250115_egypt/`:

- `governorate_pm25_3hourly.csv` — 216 area-weighted governorate/timestamp rows
- `governorate_pm25_3period.csv` — 108 period groups, with incomplete means set to null
- `spatial_period_audit.json` — machine-readable audit summary

Reproducible audit script:

`ml/evaluation/audit_ads_eac4_spatial_period_pilot.py`

Parquet mapping was read with DuckDB because the local PyArrow/pandas Parquet reader raised `Repetition level histogram size mismatch`; the file metadata and DuckDB read both confirmed 339 records and 27 governorates. No source mapping file was modified.

## Conclusions and remaining gates

1. The one-day ADS sample aligns exactly with the existing 0.75° CAMS EAC4 governorate mapping.
2. The area-weighted aggregation yields one row per governorate and native timestamp, with full mapped coverage.
3. Local three-period aggregation behaves as specified, including the prior-date overnight attribution and strict completeness rule.
4. This is a structural and data-pipeline validation only. It does not demonstrate predictive skill or representativeness against ground monitors.
5. One day is insufficient for seasonal training, forecast validation, or reliability calibration.
6. PM10 remains unqualified and must be sourced independently.
7. A multi-month/multi-season sample, full historical coverage audit, and independent observation-based evaluation are still required.

## Safety and change record

- Research staging only; no Bronze, Silver, Gold, or production writes.
- No model training, model registration, or production scheduling.
- No Databricks Jobs, checkpoints, tables, volumes, credentials, or scopes changed.
- No Git commit or push.
