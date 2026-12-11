# OpenAQ Observation Dataset v1 - QA report

Generated: 2026-12-09T21:57:39.317337+00:00

## Status
Research candidate only. Not approved for supervised training or production use.

- Bronze rows read: 1,082 across 161 Parquet files.
- Two Parquet files could not be read because of low-level Parquet repetition-level errors.
- Valid rows before deduplication: 1,015.
- Duplicate rows removed: 471.
- Unique observations after deduplication: 544.
- Quarantined rows: 67.
- Locations: 3, sensors: 7.
- Time range: 2023-09-25 15:00:00+00:00 to 2026-11-27 06:00:00+00:00.
- Missing governorate labels: 517 of 544 observations.

## Pollutant and unit coverage

| Pollutant | Unit | Rows |
|---|---|---:|
| pm1 | ug/m3 | 81 |
| pm25 | ug/m3 | 220 |
| relativehumidity | percent | 81 |
| temperature | degC | 81 |
| um003 | particles/cm3 | 81 |

## Quarantine

- invalid_timestamp|unsupported_or_missing_unit|invalid_value|invalid_coordinates: 67

## Limitations and next gates
- Coverage is sparse and geographically concentrated: three locations and seven sensors.
- Most observations have no governorate label; spatial assignment is a separate, auditable step and has not been inferred.
- PM2.5, PM1, relative humidity, temperature, and particle-number concentration remain separate variable families with separate units.
- Two unreadable Bronze Parquet files were excluded; source files were not modified.
- Time range does not imply continuous time coverage; per-sensor gap analysis remains pending.
- Exact timestamp matching against CAMS and weather has not yet been rebuilt from this v1 dataset.
- OpenAQ observations remain distinct from CAMS EAC4 modeled reanalysis targets.
