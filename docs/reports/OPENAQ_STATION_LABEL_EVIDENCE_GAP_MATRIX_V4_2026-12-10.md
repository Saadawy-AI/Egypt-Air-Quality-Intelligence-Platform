# OpenAQ Station Label Evidence Gap Matrix v4 — 2026-12-10

- Derived from manifest-verified sensor readiness v2 and station label gate v2.
- All entries are still blocked; the matrix organizes the evidence needed to reassess them.
- It does not authorize new ingestion, QA approval, label promotion or training.

## Per-sensor action matrix

| Sensor | Provider / location | Latest event / age | Historical continuity | Gate decision | Priority | First required action |
|---|---|---|---|---|---|---|
| 17538372 | AirGradient / Walkthru Earth Main | 2026-12-10T09:00:00+00:00 (0.8 h) | 1883 timestamps; max gap 16.0h; 0 gaps >24h; 10 conflicts | BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE | P2 — research reference only | Obtain independent sensor QA, calibration/maintenance evidence, averaging-period and quality-flag review, license review, owner approval and reviewer sign-off. |
| 17769647 | AirGradient / Walkthru Earth Main | No catalogue event timestamp (n/a) | 0 timestamps; max gap not available; 0 gaps >24h; 0 conflicts | BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE | P0 — no observed PM measurement | Obtain a valid PM2.5/PM10 observation and response lineage before any label assessment. |
| 2003558 | AirNow / Cairo | 2023-09-25T15:00:00+00:00 (1171.8 days) | 6367 timestamps; max gap 2898.0h; 16 gaps >24h; 0 conflicts | BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE | P0 — coordinate integrity hold | Confirm original coordinate order and point-in-polygon assignment with the provider before spatial use. |
| 7041505 | AirNow / Cairo | 2025-03-04T12:00:00+00:00 (645.9 days) | 11855 timestamps; max gap 299.0h; 6 gaps >24h; 0 conflicts | BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE | P1 — stale catalogue latest event | Obtain a genuinely current instrument observation; the API latest response currently returns an old event. |

## Shared requirements before any station-point research label can pass

- Written, independent sensor-quality assessment and review of quality flags for the actual event.
- Provider-declared and independently reviewed averaging period; do not infer one from observed timestamp spacing.
- Current calibration certificate with valid start/end dates covering the event, plus independent verification; where the instrument does not have a conventional calibration certificate, document the accepted equivalent metrological QA evidence explicitly.
- Temporal-coverage review against the intended research window, including gaps, duplicates and conflicting station-time values.
- Exact measurement, sensor-catalogue and location-catalogue response lineage, raw hashes and timezone-aware retrieval/event timestamps.
- Coordinate order and unique CAPMAS point-in-polygon membership; resolve sensor 2003558 before any spatial comparison.
- License/reuse review, explicit provider/data-owner approval for research reuse, and reviewer sign-off.
- Separate decision on the intended comparison support. Point observations remain point references; they are not national/governorate aggregate labels.

## Summary

- status: OPENAQ_STATION_LABEL_EVIDENCE_GAP_MATRIX_BUILT
- pm_sensors: 4
- eligible_station_point_research_labels: 0
- eligible_governorate_area_labels: 0
- eligible_operational_predictors: 0
- sensors_with_live_pm_records: 3
- sensors_with_coordinate_review_hold: 1
- sensors_without_measurements: 1
- sensor_readiness_manifest_sha256: b3a001ba6062ef1a332273e6c8881da4928f7d4d883f24056c34aab8e686ad16
- station_label_gate_manifest_sha256: 10ccbb05ddc08c87953e188e8de84089ad6193e49a5856fb28ad55c7b60fe3ea

### Priorities

- P2 — research reference only: 1
- P0 — no observed PM measurement: 1
- P0 — coordinate integrity hold: 1
- P1 — stale catalogue latest event: 1

## Non-actions

- No source measurement or sensor metadata was modified.
- No conflicts were resolved and no measurement was dropped.
- No sensor or event was approved as a label.
- No OpenAQ/Open-Meteo API call, Kafka publication, Databricks/Azure action, paid compute, model training/tuning, deployment or Git commit/push occurred.

Detailed CSV: data/processed/ml_multisource_v9/openaq_station_label_gap_matrix_v4/openaq_station_label_evidence_gap_matrix.csv.
