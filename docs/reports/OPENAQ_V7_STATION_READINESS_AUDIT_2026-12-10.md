# OpenAQ v7 Live Station Readiness Audit — 2026-12-10

## Scope

- Offline audit of the single approved live OpenAQ run and v7 panel.
- No API requests, Kafka writes, data merges, labels promoted, or model training.
- Freshness bands are descriptive comparisons of event valid time with exact HTTP retrieval time; they are not sensor QA acceptance thresholds.

## Results

- live_records: 7
- pm25_records: 3
- pm10_records: 0
- pm1_records: 1
- other_non_pm_target_records: 3
- complete_exact_response_lineage_records: 7
- records_with_valid_retrieval_age: 7
- pm25_within_24h: 1
- pm25_over_30d_old: 2
- pm25_exact_matches_existing_historical_station_panel: 0
- distinct_pm25_sensors: 3
- distinct_governorates: 1
- monitor_flag_true: 2
- monitor_flag_false: 5
- provider_availability_verified: 0
- pm10_ground_station_labels: 0

## Record-level results

| Sensor | Location | Pollutant | Value | Valid time (UTC) | Age (h) | Monitor | Unit | Decision |
|---|---|---|---:|---|---:|---|---|---|
| 2003558 | 352828 | PM25 | 35.0 | 2023-09-25T15:00:00+00:00 | 28127.067 | True | µg/m³ | EXCLUDE_STALE_LATEST_MEASUREMENT |
| 7041505 | 1621200 | PM25 | 14.8 | 2025-03-04T12:00:00+00:00 | 15506.068 | True | µg/m³ | EXCLUDE_STALE_LATEST_MEASUREMENT |
| 17538371 | 6528506 | PM1 | 24.4 | 2026-12-10T13:00:00+00:00 | 1.068 | False | µg/m³ | EXCLUDE_NON_PM_TARGET |
| 17538372 | 6528506 | PM25 | 39.1 | 2026-12-10T13:00:00+00:00 | 1.068 | False | µg/m³ | HOLD_LOW_COST_OR_UNAPPROVED_STATION_QA |
| 17538373 | 6528506 | RELATIVEHUMIDITY | 35.0 | 2026-12-10T13:00:00+00:00 | 1.068 | False | % | EXCLUDE_NON_PM_TARGET |
| 17538374 | 6528506 | TEMPERATURE | 20.1 | 2026-12-10T13:00:00+00:00 | 1.068 | False | c | EXCLUDE_NON_PM_TARGET |
| 17538375 | 6528506 | UM003 | 1383.0 | 2026-12-10T13:00:00+00:00 | 1.068 | False | particles/cm³ | EXCLUDE_NON_PM_TARGET |

## Assessment

- The live API response returned a mix of pollutant and non-pollutant sensors; only PM2.5/PM10 rows are candidates for particulate labels. PM1, temperature, relative humidity, and particle-count observations are not substituted for PM2.5/PM10.
- The latest PM2.5 reading may be considered a reference candidate only after sensor QA and spatial/temporal support review. A non-monitor location flag or low-cost sensor ownership/provider context prevents automatic promotion to regulatory-grade truth.
- The two PM2.5 measurements returned from other location/sensor IDs are historical latest values by event time despite being retrieved now; retrieval recency does not make the observations current.
- No PM10 observation was present in this bounded response. No evidence supports national PM10 station validation.
- Exact API response retrieval lineage is present for all seven records, but provider publication/availability is unverified. This is acceptable evidence for provenance, not for point-in-time operational predictor eligibility.
- Exact duplicate comparison is performed against the existing OpenAQ PM2.5 station panel; matches must not be added again to the training labels.

## Decision

**No new OpenAQ row is promoted to an ML label by this audit.** Keep all records as source references. Continue station QA only for the recent PM2.5 candidate; keep stale event-time records excluded from current validation, and retain all point measurements as station-level rather than governorate-area labels.

Detailed CSV: data/processed/ml_multisource_v7/openaq_station_readiness_audit/live_openaq_measurements.csv.
