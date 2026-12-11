# OpenAQ Station Label Gate — Current Evidence Evaluation v2

- All PM2.5 inventory sensors were checked against the fail-closed station-label evidence contract.
- Only a station-point research-validation track can pass this gate; governorate-area labels and operational predictors are always false.
- Passing would require exact source-response lineage, explicit averaging-period review, source flags review, independently approved sensor QA, an in-date calibration certificate, temporal coverage review, no event conflicts, original-axis CAPMAS coordinate verification, license review, data-owner approval, and reviewer sign-off.
- No approval evidence was assumed from isMonitor metadata, a polygon match, a recent event, or a retrieval timestamp.
- Measurement responses and their sensor/location catalogue responses are each checked for exact HTTP-response binding, SHA-256, HTTP success and response-received timestamp.

## Summary

- status: OPENAQ_STATION_LABEL_GATE_EVALUATED
- pm25_sensors_evaluated: 4
- eligible_station_point_research_labels: 0
- eligible_operational_predictors: 0
- eligible_governorate_area_labels: 0
- live_rows_with_exact_measurement_response: 3
- live_rows_with_sensor_catalogue_response_lineage: 3
- live_rows_with_location_catalogue_response_lineage: 3
- built_at_utc: 2026-12-10T15:49:45.944632+00:00

### Decisions

- BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE: 4

### Most common blockers

- averaging_period_explicit_and_reviewed: 4
- calibration_certificate_valid_for_event: 4
- data_owner_approval_present: 4
- license_reuse_review_passed: 4
- quality_flags_reviewed_and_clear: 4
- reviewer_signoff_present: 4
- sensor_quality_independently_approved: 4
- temporal_coverage_review_passed: 4
- original_axis_coordinate_verified: 2
- event_time_timezone_aware: 1
- event_value_conflict_cleared: 1
- exact_http_response_binding: 1
- finite_non_negative_value: 1
- location_catalogue_exact_response_lineage: 1
- raw_response_body_sha256_present: 1
- response_retrieval_timestamp_present: 1
- retrieval_not_before_event: 1
- sensor_catalogue_exact_response_lineage: 1
- source_record_identity_present: 1

## Sensor-level results

| Sensor | Event time (UTC) | Value | Decision | Blockers |
|---|---|---:|---|---|
| 17538372 | 2026-12-10T13:00:00Z | 39.1 | BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE | ["averaging_period_explicit_and_reviewed", "quality_flags_reviewed_and_clear", "sensor_quality_independently_approved", "calibration_certificate_valid_for_event", "temporal_coverage_review_passed", "license_reuse_review_passed", "data_owner_approval_present", "reviewer_signoff_present"] |
| 17769647 | No measurement | nan | BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE | ["finite_non_negative_value", "source_record_identity_present", "event_time_timezone_aware", "raw_response_body_sha256_present", "exact_http_response_binding", "response_retrieval_timestamp_present", "retrieval_not_before_event", "sensor_catalogue_exact_response_lineage", "location_catalogue_exact_response_lineage", "averaging_period_explicit_and_reviewed", "quality_flags_reviewed_and_clear", "sensor_quality_independently_approved", "calibration_certificate_valid_for_event", "temporal_coverage_review_passed", "event_value_conflict_cleared", "original_axis_coordinate_verified", "license_reuse_review_passed", "data_owner_approval_present", "reviewer_signoff_present"] |
| 2003558 | 2023-09-25T15:00:00Z | 35.0 | BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE | ["averaging_period_explicit_and_reviewed", "quality_flags_reviewed_and_clear", "sensor_quality_independently_approved", "calibration_certificate_valid_for_event", "temporal_coverage_review_passed", "original_axis_coordinate_verified", "license_reuse_review_passed", "data_owner_approval_present", "reviewer_signoff_present"] |
| 7041505 | 2025-03-04T12:00:00Z | 14.8 | BLOCKED_STATION_LABEL_EVIDENCE_INCOMPLETE | ["averaging_period_explicit_and_reviewed", "quality_flags_reviewed_and_clear", "sensor_quality_independently_approved", "calibration_certificate_valid_for_event", "temporal_coverage_review_passed", "license_reuse_review_passed", "data_owner_approval_present", "reviewer_signoff_present"] |

## Non-actions

- No source measurement was changed or deleted.
- No sensor or event was approved as a label.
- No station point was promoted to a governorate-area label.
- No model training/tuning, API call, Kafka publish, Databricks/Azure action, paid compute, deployment, Git commit or push occurred.

- Output Parquet/CSV and JSON summary hashes were verified against the generated artifact manifest.
Decision ledger: data/processed/ml_multisource_v9/openaq_station_label_gate_v2/station_label_gate_decisions.csv.
