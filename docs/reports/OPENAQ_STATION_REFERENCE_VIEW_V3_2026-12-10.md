# OpenAQ PM2.5/PM10 Lossless Station Reference View v3 — 2026-12-10

## Scope and controls

- Offline, versioned derived view built from SHA-256/row-count-verified v9 OpenAQ Bronze and historical station panels.
- Spatial qualification uses the separately audited historical CAPMAS 2017 point-in-polygon artifact, matched by station/location and verified by its source report.
- A verified original-axis polygon match can clear a missing free-text governorate label for coordinate QA only; it does not approve sensor quality or label use.
- The sensor 2003558/location 352828 group remains blocked because the original-axis point is unresolved against an invalid reference geometry and reversed-axis diagnostics indicate a possible axis swap.
- Grouping grain: sensor/station ID × location ID × pollutant × UTC event time.
- Repeated Kafka copies are represented as counts and retained offset/hash/source-record lists; original Bronze events remain unchanged.
- Different values or units at the same station/time are retained as variants and flagged as conflicts; no value is selected.
- Unit normalization harmonizes text aliases only. No physical unit conversion is performed.
- PM1, temperature, relative humidity and particle-count events are excluded from the PM2.5/PM10 particulate reference view; they remain in the raw Bronze source panel.
- Every group is non-label and non-operational by construction. No source availability or station QA approval is inferred.

## Results

- status: OPENAQ_STATION_REFERENCE_VIEW_BUILT
- bronze_pm25_pm10_variable_rows: 518
- reference_event_groups: 221
- distinct_station_ids: 3
- distinct_location_ids: 3
- distinct_measurement_variant_grains: 226
- invalid_event_identity_rows: 0
- bronze_duplicate_transport_copies_beyond_one_per_variant: 292
- event_groups_with_bronze_value_conflicts: 5
- event_groups_with_historical_only_variants: 5
- event_groups_with_partial_historical_value_set_conflicts: 5
- event_groups_with_axis_swap_flags: 1
- event_groups_with_spatial_evidence: 221
- event_groups_with_verified_original_axis_capmas_match: 220
- event_groups_with_original_axis_capmas_spatial_block: 1
- event_groups_with_response_lineage: 3
- event_groups_with_provider_availability_verified: 0
- candidate_labels_promoted: 0
- operational_pit_eligible_groups: 0
- source_panel_mutated: 0
- source_rows_deleted: 0
- conflicts_resolved: 0
- spatial_evidence_path: data/processed/ml_multisource_v8/openaq_spatial_qa/historical_station_panel_spatial_audit.csv
- spatial_evidence_sha256: b7ff0324a7d9d87e8035d02b8bc74fa17d22c494aec89e17035ab872d134f622
- spatial_evidence_report: docs/reports/OPENAQ_V8_HISTORICAL_STATION_SPATIAL_AUDIT_2026-12-10.md
- source_bronze_panel_rows: 1,022
- source_historical_station_panel_rows: 20,116
- source_bronze_panel_sha256: 18c64502de962e11af275989dfac0e422a588d07dd347f8cb858a2cbff2a234f
- source_historical_station_panel_sha256: a532244698f4cb93819eddbc731589d7dd72565c6781fa8a70c34bcd01957fb7
- source_registry_sha256: 138bb46ad732b6098c8d437d43562028f4e58e40f18374c7771866a2a332fc01
- built_at_utc: 2026-12-10T15:32:18.311794+00:00

### Decision counts

- REFERENCE_ONLY_SENSOR_QA_AND_LABEL_APPROVAL_PENDING: 210
- QUARANTINE_STATION_TIME_VALUE_CONFLICT: 10
- HOLD_COORDINATE_AXIS_REVIEW: 1

### Pollutant coverage

- PM25: 518 variable rows

## Interpretation

- A repeated Bronze row or Kafka offset is transport/retrieval history, not an independent environmental observation.
- Station-time conflicts are preserved as multi-value event groups and quarantined for future supervised evaluation.
- The previously identified potential axis-inversion group remains held for coordinate review; source coordinates are unchanged.
- Missing governorate text is no longer treated as a spatial failure where the independent original-axis CAPMAS point-in-polygon audit establishes a unique Cairo polygon match; all such observations still require sensor QA.
- The recent low-cost PM2.5 event remains a reference candidate only. It is not an approved label or regulatory-grade ground truth.
- Exact response retrieval lineage does not prove provider publication/availability time. Operational PIT eligibility remains false.
- No point observation is converted into a governorate-area label.

## Artifacts

- data/processed/ml_multisource_v9/openaq_station_reference_v3/openaq_pm25_pm10_reference_event_groups.parquet
- data/processed/ml_multisource_v9/openaq_station_reference_v3/openaq_pm25_pm10_reference_event_groups.csv
- data/processed/ml_multisource_v9/openaq_station_reference_v3/reference_view_summary.json
- data/processed/ml_multisource_v9/openaq_station_reference_v3/artifact_manifest.json

## Non-actions

- No OpenAQ/Open-Meteo API request or Kafka publication.
- No source panel mutation, row deletion, or conflict resolution.
- No model training/tuning, Databricks/Azure job, paid compute, registry/ML Gold, deployment, Git commit or push.
