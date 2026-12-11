# OpenAQ Coordinate QA and Multi-Source v9 Refresh — 2026-12-10

## Executive status

OpenAQ coordinate anomaly screening is now attached to both the normal ingestion pipeline and historical backfill code. The screen preserves source coordinates and governorate labels unchanged; it adds metadata only. The multi-source v9 panel refresh stores this diagnostic alongside the seven exact-response-lineage live records.

The v9 refresh remains research-preparation only. No OpenAQ source row was deleted, no coordinate was automatically swapped, no station observation was promoted to an ML label, no point-to-governorate-area join was performed, and no new model was trained.

## Coordinate anomaly evidence

The historical PM2.5 station panel contains 20,116 rows across three location/sensor/coordinate groups.

- Location 352828 / sensor 2003558: 6,367 rows. Original source coordinate is latitude 31.23378, longitude 30.04102. Its original-order point is covered by the diagnostic in-memory repaired Alexandria geometry; reversing the coordinate order yields a unique Cairo match across the 27 CAPMAS polygons. 6,366 rows carry Cairo text, and one row has a missing governorate text field.
- Location 1621200 / sensor 7041505: 11,855 rows. Original order matches Cairo. One row has missing governorate text.
- Location 6528506 / sensor 17538372: 1,894 rows. Original order matches Cairo. 1,890 rows have missing governorate text.

Two CAPMAS 2017 source polygons (Alexandria and Damietta) are self-intersecting. Shapely make_valid was used in memory only to inspect the suspect point; the repaired geometry was not saved or substituted for the official CAPMAS panel. The full panel audit found 6,367 suspect coordinate rows associated with sensor 2003558. No coordinate or geometry was changed.

Supporting reports:
- docs/reports/OPENAQ_V8_HISTORICAL_STATION_SPATIAL_AUDIT_2026-12-10.md
- docs/reports/OPENAQ_V8_CAPMAS_INVALID_GEOMETRY_DIAGNOSTIC_2026-12-10.md
- docs/reports/OPENAQ_V8_CAPMAS_POINT_IN_POLYGON_AUDIT_2026-12-10.md

## Ingestion and historical backfill changes

Added ingestion/utils/openaq_coordinate_quality.py.

assess_openaq_location_coordinates:
- checks numeric coordinate ranges and a declared governorate label;
- computes Haversine distance to the declared governorate centroid and to the same centroid under the reversed-axis diagnostic;
- reports POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP when the original distance exceeds the configured 80 km anomaly threshold and the reversed order is close to the declared governorate centroid;
- also reports missing/unknown label, out-of-range coordinates, centroid-compatible and other mismatch states;
- always returns both coordinate-assignment and axis-correction authorization flags as false.

Updated:
- ingestion/openaq/pipeline.py
- ingestion/backfill_openaq.py

Both code paths append coordinate QA JSON, QA status, a potential-axis-swap flag and original/reversed centroid distances to each normalized record's metadata. The original source latitude and longitude fields are preserved. The helper is an anomaly screen, not a CAPMAS polygon assignment or sensor-quality approval.

Regression coverage:
- six helper tests for ordinary Cairo coordinates, suspected axis inversion, missing/bad coordinates, unknown labels and invalid thresholds;
- a live-pipeline test proving the original coordinate values remain unchanged while the suspect status is attached;
- a historical-backfill test proving the same non-mutating diagnostic is emitted.

No backfill job or new API call was run.

## v9 multi-source panel refresh

Created data/processed/ml_multisource_v9 as a copy-forward from v8.

- 19 source panels registered.
- OpenAQ Bronze: 1,022 variable-level rows.
- Seven new live records retain exact measurement-response hashes, retrieval timestamps, HTTP binding, sensor-catalogue response hashes and location-catalogue response hashes.
- Provider availability verified: zero.
- Every OpenAQ Bronze row has a derived coordinate QA status where the governorate label is available; 8 variable rows are flagged as potential axis swaps, 48 are centroid-compatible, and 966 have missing/unknown governorate labels.
- No source coordinates are changed. These counts are variable-level panel rows and must not be interpreted as counts of independent measurement events.

Reports:
- docs/reports/ML_MULTI_SOURCE_PANEL_BUILD_V9_2026-12-10.md
- docs/reports/ML_MULTI_SOURCE_CANONICAL_ADAPTER_AUDIT_V9_2026-12-10.md
- docs/reports/ML_MULTI_SOURCE_PIT_READINESS_AUDIT_V9_2026-12-10.md

Canonical staging remains 1,026,359 rows, all blocked by required source evidence. All 19 panels were audited, none were missing, and PIT-ready rows remain zero.

## Measurement deduplication and station-time conflicts

Read-only comparison of 518 PM2.5 Bronze variable rows with the historical OpenAQ PM2.5 station panel found:
- 226 unique station/event/value/unit grains;
- 225 grains / 517 Bronze rows match the existing historical panel;
- one new grain / one Bronze row is not represented in the historical panel: sensor 17538372 / location 6528506, PM2.5 39.1 µg/m³ at 2026-12-10 13:00 UTC (retrieved at 14:04 UTC). The location is marked as non-monitor/low-cost and remains reference-only;
- 30 Bronze event grains contain repeat Kafka copies, representing 292 extra variable rows beyond one copy per grain;
- sensor 2003558 has 124 Bronze copies with 124 Kafka offsets for one old event (2023-09-25 15:00 UTC, PM2.5 35.0 µg/m³), which is already represented in the historical station panel. These are repeated copies of one old observation, not 124 independent measurements.

A station-time conflict audit found five Bronze sensor-time groups with multiple values and ten historical station-panel sensor-time groups with multiple values. Five common station-time grains have partial cross-panel value-set coverage: the Bronze value is present in the historical set, but the historical panel retains another competing value. No value was selected automatically.

Supporting reports:
- docs/reports/OPENAQ_V9_MEASUREMENT_DEDUP_AUDIT_2026-12-10.md
- docs/reports/OPENAQ_V9_STATION_TIME_CONFLICT_AUDIT_2026-12-10.md

No deduplication, conflict resolution, label promotion or source-row deletion was performed. Future deduplication should be a versioned downstream reference view preserving all source offsets and hashes.

## Validation and boundaries

- Full unit suite: 521 passed, 13 skipped, one non-blocking Joblib physical-core detection warning.
- Focused OpenAQ response-lineage, coordinate QA, pipeline and historical-backfill regression tests passed.
- Ruff, compilation, v9 registry/file hash and canonical artifact integrity checks passed.
- git diff --check passed after removal of a trailing blank line in a regression test.
- No additional OpenAQ API request, Open-Meteo API request, Kafka publication, Airflow DAG or scheduler execution, Azure Event Hubs, Databricks job, paid compute, model training/tuning, registry write, ML Gold publication, production deployment, Git commit or push occurred.

## Decision

Quarantine all 6,367 historical PM2.5 rows from sensor 2003558 for spatial ML use until the provider's original coordinate order is independently confirmed. Keep all raw coordinates unchanged. Treat the single new recent PM2.5 observation from sensor 17538372 as a low-cost reference candidate, not regulatory ground truth or an approved label. Resolve conflicting station-time variants before supervised evaluation. Multi-source PIT readiness remains blocked at zero.
