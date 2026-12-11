# EAQI Five-Day Local Source Readiness

- Generated (Cairo): 2026-12-10T22:01:53.928518+02:00
- Evidence audit timestamp: 2026-12-09T00:11:24.398858+00:00
- Scope: read-only local files; no API, ingestion, training, or cloud actions.

## Readiness decision

**Five-day operational prediction is not ready from the currently stored evidence.**

## Existing Open-Meteo coverage evidence

The live audit below was retrieved on 2026-12-09 and is historical evidence, not a current refresh.
That audit queried PM2.5 and US AQI, but did not provide equivalent PM10 hourly coverage evidence.

| Local date | PM2.5 governorates with 24 valid hours | PM2.5 valid hourly rows / 648 | Weather variables |
|---|---:|---:|---|
| 2026-12-09 | 0/27 | 594/648 | incomplete |
| 2026-12-10 | 27/27 | 648/648 | 648/648 complete |
| 2026-12-11 | 27/27 | 648/648 | 648/648 complete |
| 2026-12-12 | 27/27 | 648/648 | 648/648 complete |
| 2026-12-13 | 0/27 | 405/648 | 648/648 complete |
| 2026-12-14 | 0/27 | 0/648 | 648/648 complete |
| 2026-12-15 | 0/27 | 0/648 | 648/648 complete |
| 2026-12-16 | 0/27 | 0/648 | incomplete |

## Latest local AQI Gold snapshot

- Snapshot generated (Cairo): 2026-12-10T03:32:52.981168+02:00
- Latest common model hour (Cairo): 2026-12-10T03:00:00
- Forecast rows: 1242 across 27 governorates
- Forecast timestamps: 46 hourly points across 27 governorates
- Forecast window (Cairo): 2026-12-10T04:00:00 to 2026-12-12T01:00:00
- Existing snapshot is not a five-day forecast; its local series has only the stored hourly horizon.


## CAMS Global Forecast local panels

| Cohort panel | Rows | Governorates | PM2.5 / PM10 | Forecast leads | Verified availability rows |
|---|---:|---:|---:|---|---:|
| cams_global_forecast_20261110_20261117_v3_forecast_panel.parquet | 1664 | 26 | PM25: 832, PM10: 832 | 24h: 832, 48h: 832 | 0 |
| cams_global_forecast_20261118_20261125_v1_forecast_panel.parquet | 1664 | 26 | PM25: 832, PM10: 832 | 24h: 832, 48h: 832 | 0 |

## NOAA GFS → CAMS EAC4 research emulator

- Snapshot: 76e967534c9224ec1f3f71100f165bf480e601ef0b87e501c55a6ce56030681e
- Target semantics: modeled_reanalysis_value
- Rows / governorates / features: 117936 / 27 / 38
- Maximum archived GFS lead: 186 hours
- Operationally eligible: False

## Local freshness and geography notes

- Bronze partitions: {"air_quality": {"partition_count": 11, "earliest_partition": "2026-11-15", "latest_partition": "2026-11-27"}, "weather": {"partition_count": 11, "earliest_partition": "2026-11-15", "latest_partition": "2026-11-27"}, "openaq_measurements": {"partition_count": 12, "earliest_partition": "2026-11-15", "latest_partition": "2026-12-10"}}
- Governorate lookup-location quality: 27/27 inside matching CAPMAS 2017 polygons
- Duplicate lookup coordinates: []
- Outside/unmatched locations: []

## Required gates before inference

- Obtain a fresh, response-bound, per-governorate PM2.5 and PM10 forecast input set with complete period coverage.
- Qualify source initialization, run ID, retrieval time, provider availability time, and exact response hash.
- Keep the validated CAPMAS polygon-membership check in CI for all 27 governorate lookup coordinates.
- Keep EAC4 emulator output separate from station-observation or provider-forecast semantics.
- Validate shared feature schema and temporal backtesting before any public prediction is shown.
- Show only complete dates; never fill missing concentration values.

## Machine-readable evidence

docs/reports/EAQI_FIVE_DAY_LOCAL_SOURCE_READINESS_2026-12-10.json
