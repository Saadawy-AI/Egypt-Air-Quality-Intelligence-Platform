# OpenAQ Sensor Readiness Evidence Ledger v2 — 2026-12-10

## Scope and evidence

- Offline audit using the frozen OpenAQ Egypt availability inventory, live run evidence, v9 station/Bronze panels, reference view v3, and historical CAPMAS point-in-polygon audit.
- No new OpenAQ request or Kafka publication was made.
- Provider metadata flags such as isMonitor are treated as source assertions, not independent certification.
- Observed timestamp spacing is descriptive only; it does not prove the configured averaging interval or calibration.
- The inventory contains provider-supplied coverage.percentCoverage values above 100 (including 218,500); these fields are retained as raw evidence but are not interpreted as percentages or accepted as QA pass criteria.
- The 09:50 UTC inventory snapshot preceded the 14:04 UTC live measurement retrieval; catalogue latest-event time is therefore kept separate from the later live event/retrieval timestamps.
- Calibration, maintenance, QA validation, and direct owner sign-off evidence are not present in the inspected artifacts.

## Summary

- status: OPENAQ_SENSOR_READINESS_LEDGER_BUILT
- inventory_observed_at_utc: 2026-12-10T09:50:46.856339+00:00
- locations: 4
- sensors: 12
- pm25_sensors: 4
- pm10_sensors: 0
- pm25_sensors_with_observations: 3
- pm25_sensors_without_observations: 1
- pm25_sensors_with_live_pm_measurements: 3
- pm25_sensors_with_inventory_latest_over_24h_old: 2
- sensors_with_catalogue_percent_coverage_over_100: 7
- sensors_with_coordinate_axis_review: 1
- sensor_quality_approved: 0
- calibration_evidence_present: 0
- independent_owner_approval: 0
- provider_availability_verified: 0
- candidate_labels_promoted: 0
- operational_pit_predictors_approved: 0
- source_policy: {'source_measurements_modified': False, 'source_rows_deleted': 0, 'sensor_qa_inferred': False, 'calibration_inferred': False, 'provider_availability_inferred': False, 'label_eligibility_inferred': False}
- inventory_manifest_sha256: 01de4fce97788426d2556f676a06e0559090defe4f296431afa7457d0ba1e24a
- locations_sha256: d74ddbce41406fd2640caf2eeae4646baaf5f6fd93a7ce4ebed96ac4bfb43fed
- sensors_sha256: 5e7e8f0572ad3875c3845346a6ab781154dfd43242f55338cd01990474db9b08
- live_run_ref: openaq_live_20261210T140401Z_0c86160c
- live_run_summary_sha256: b19e3fa9fe04a91e973f255e497dc02f038f214ffec7c437dbdbc77c3f1664e1
- live_records_sha256: 0f7d8f46db5e189c92235390c1de42adebc01e7523303f7bb6ee45664dc175b4
- v9_panel_registry_sha256: 138bb46ad732b6098c8d437d43562028f4e58e40f18374c7771866a2a332fc01
- historical_station_panel_sha256: a532244698f4cb93819eddbc731589d7dd72565c6781fa8a70c34bcd01957fb7
- bronze_panel_sha256: 18c64502de962e11af275989dfac0e422a588d07dd347f8cb858a2cbff2a234f
- reference_view_v3_artifact_manifest_sha256: 45eb342b75c253d606dae925c511a81cbed4f5877a2765bc2fbc53c01ab5ef73
- reference_view_v3_summary_sha256: bbcc418d5cf66b48ceb50a094ba6b16c20bb1129c8ad9fcc4513a664873ddf72
- capmas_spatial_audit_sha256: b7ff0324a7d9d87e8035d02b8bc74fa17d22c494aec89e17035ab872d134f622
- built_at_utc: 2026-12-10T15:42:55.169304+00:00

### Decisions

- EXCLUDE_NON_PM_TARGET_SENSOR: 8
- REFERENCE_ONLY_NON_MONITOR_SENSOR_QA_REQUIRED: 1
- BLOCKED_NO_MEASUREMENTS: 1
- HOLD_COORDINATE_AXIS_REVIEW: 1
- BLOCKED_SENSOR_QUALITY_AND_CALIBRATION_APPROVAL: 1

## PM2.5 sensor assessment

| Sensor | Location | Provider / owner | Monitor flag | Historical timestamps | Catalogue latest event (UTC) | Catalogue age at snapshot (h) | Latest live PM event (UTC) | Live event age at response (h) | CAPMAS / coordinate | Decision |
|---|---|---|---:|---:|---|---:|---|---:|---|---|
| 17538372 | Walkthru Earth Main | AirGradient / Walkthru Earth | False | 1883 | 2026-12-10T09:00:00+00:00 | 0.846 | 2026-12-10T13:00:00+00:00 | 1.068 | REFERENCE_SPATIAL_MATCH_ONLY_REQUIRES_STATION_QA | REFERENCE_ONLY_NON_MONITOR_SENSOR_QA_REQUIRED |
| 17769647 | Walkthru Earth Main | AirGradient / Walkthru Earth | False | 0 | None | nan | None | nan | NO_SENSOR_LEVEL_CAPMAS_EVIDENCE | BLOCKED_NO_MEASUREMENTS |
| 2003558 | Cairo | AirNow / Unknown Governmental Organization | True | 6367 | 2023-09-25T15:00:00+00:00 | 28122.846 | 2023-09-25T15:00:00+00:00 | 28127.067 | QUARANTINE_COORDINATE_ASSIGNMENT_PENDING_SOURCE_VERIFICATION | HOLD_COORDINATE_AXIS_REVIEW |
| 7041505 | Cairo | AirNow / Unknown Governmental Organization | True | 11855 | 2025-03-04T12:00:00+00:00 | 15501.846 | 2025-03-04T12:00:00+00:00 | 15506.068 | REFERENCE_SPATIAL_MATCH_ONLY_REQUIRES_STATION_QA | BLOCKED_SENSOR_QUALITY_AND_CALIBRATION_APPROVAL |

## Historical PM2.5 timestamp-spacing diagnostics

| Sensor | Unique timestamps | Median gap (h) | P95 gap (h) | Maximum gap (h) | Gaps over 24h | Conflicting station-times |
|---|---:|---:|---:|---:|---:|---:|
| 2003558 | 6367 | 1.0 | 1.0 | 2898.0 | 16 | 0 |
| 7041505 | 11855 | 1.0 | 1.0 | 299.0 | 6 | 0 |
| 17538372 | 1883 | 1.0 | 1.0 | 16.0 | 0 | 10 |
| 17769647 | 0 | — | — | — | 0 | 0 |

These statistics are calculated from distinct historical PM2.5 event timestamps. They are descriptive time-spacing diagnostics only; they do not prove an instrument's configured averaging period, completeness, calibration, or fitness for ground-truth labeling.
## Decision controls

- None of the 12 inventory sensors is approved as a training label or PIT predictor.
- Sensor 2003558 / location 352828 remains quarantined pending coordinate-order verification; the live latest response was about 28,127 hours old at retrieval and must not be treated as a current PM2.5 measurement.
- Sensor 7041505 / location 1621200 is provider-marked monitor and has historical Cairo polygon membership, but its latest recorded event is from 2025-03-04 and the live latest response was about 15,506 hours old at retrieval; sensor QA/calibration approval remains absent.
- Sensor 17538372 / location 6528506 is provider-marked non-monitor and is a low-cost AirGradient reference site. The live PM2.5 event at 13:00 UTC was retrieved at 14:04 UTC (about 1.07 hours after event time); it remains reference-only and is not approved ground truth.
- Sensor 17769647 / location 6552064 has no first/last observation timestamp or latest value in the frozen inventory; it is not an available measured sensor for this cohort.
- OpenAQ inventory contains no PM10 sensors, so there is no PM10 station validation source in this inventory.
- The six ancillary sensors (PM1, RH, temperature, PM0.3 count) are not PM2.5/PM10 labels.
- Point-to-governorate-area promotion is prohibited; current PM sensors remain concentrated in Cairo.

## Non-actions

- No calibration or sensor-quality claim was inferred.
- No source data changed, no rows deleted, no labels promoted.
- No model training/tuning, cloud jobs, paid compute, registry/ML Gold, deployment, Git commit or push.

Detailed ledger: data/processed/ml_multisource_v9/openaq_sensor_readiness_v2/sensor_readiness_ledger.csv.
