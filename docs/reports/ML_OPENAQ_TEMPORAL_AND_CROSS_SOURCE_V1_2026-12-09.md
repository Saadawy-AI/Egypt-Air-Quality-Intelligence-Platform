# OpenAQ Temporal Coverage and Cross-Source Assessment v1

Generated: 2026-12-09

## Stage 1 — Sensor/pollutant temporal coverage
- Sensor-pollutant groups: 7
- Hourly coverage is measured over each sensor/pollutant's own observed time window; gaps are not imputed.
- Detailed output: sensor_pollutant_hourly_coverage.csv

## Stage 2 — PM2.5 continuity
- PM2.5 rows: 220
- Sensor/location profiles: 3
- No interpolation or synthetic observations were created.

## Stage 3 — OpenAQ ↔ CAMS EAC4
- PM2.5 observations: 220
- Rows with explicit governorate: 7
- Exact governorate/date/period matches: 1
- Station point observation is compared with governorate-area-weighted CAMS EAC4 period mean; not point-to-grid collocation or ground-truth equivalence.
- All matches remain point-in-time ineligible.

## Stage 4 — OpenAQ ↔ weather
- Existing exploratory weather artifact present: True
- Legacy rows overlapping current v1 PM2.5 sensor/timestamp keys: 47
- Existing weather join remains exploratory because provider vintage and per-response availability are not proven.

## Stage 5 — ML readiness
- OpenAQ observation-supervised: not approved; sparse/irregular coverage and governorate gaps.
- CAMS EAC4 reanalysis-supervised: research candidate only; explicitly modeled targets.
- Cross-source calibration: exploratory only.
- Operational forecast: not eligible until historical forecast vintages and point-in-time availability are proven.
- No training, registration, ML Gold publication, DAG/checkpoint changes or production inference performed.

## Outputs
- sensor_pollutant_hourly_coverage.csv
- pm25_continuity_assessment.csv
- openaq_cams_eac4_governorate_period_matched.parquet
- openaq_weather_v1_overlap_exploratory.csv (if compatible)
- manifest.json
