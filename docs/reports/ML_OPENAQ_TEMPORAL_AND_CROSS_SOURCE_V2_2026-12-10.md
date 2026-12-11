# OpenAQ v2 Temporal Coverage and Cross-Source Assessment

Generated: 2026-12-09T22:27:14.392410+00:00

## PM2.5 temporal coverage
- Observation variants retained: 20116
- Unique semantic event identities: 20105
- Independent sensors: 3 across 3 locations.
- Exact 1h/24h/48h/168h timestamp pairs: {'1h': 19962, '24h': 19316, '48h': 18991, '168h': 18140}.
- Coverage is calculated per sensor/pollutant observed window; gaps are not filled and time span is not treated as continuity.

## CAMS EAC4 matching
- Spatially qualified PM2.5 variants: 13749
- Timestamp-in-period exploratory matches: 9767
- Spatially qualified PM2.5 variants without a CAMS period match: 3982
- These compare station point measurements with governorate-area-weighted modeled period means; not ground truth and not point-to-grid collocation.

## Weather matching
- Exact sensor/timestamp overlaps with the legacy weather artifact: 602
- Exploratory only: provider/model vintage and availability-at-origin are not proven.

## ML readiness
- OpenAQ observation-supervised: not training approved; sparse, multi-period sensor coverage and unresolved spatial conflict.
- CAMS EAC4 supervised: research candidate only, explicitly modeled targets.
- Cross-source calibration: exploratory only due spatial-support differences.
- Operational forecast: not eligible until historical forecast vintages and point-in-time availability are proven.
- No training, model registration, ML Gold publication, DAG/checkpoint changes, or production inference performed.

## Outputs
- pm25_sensor_temporal_coverage.csv
- pm25_sensor_profiles.csv
- openaq_cams_eac4_governorate_period_matched.parquet
- openaq_pm25_spatially_qualified_unmatched_to_cams.parquet
- openaq_weather_v2_overlap_exploratory.csv (if compatible)
- manifest.json
