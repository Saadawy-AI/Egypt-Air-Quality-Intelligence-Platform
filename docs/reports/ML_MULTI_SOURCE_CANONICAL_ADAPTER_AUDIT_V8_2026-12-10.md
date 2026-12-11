# EAQI Multi-Source Canonical Adapter Audit

- Source panels covered: 19
- Canonical adapter panels: 5
- Metadata-only panels: 14
- Canonical rows emitted: 1,026,359
- Verified provider-availability rows: **0**
- Operational PIT approval: **NO**
- Training authorization: **NO**

| Panel | Track | Rows | Retrieval timestamps | Verified availability | Source artifact SHA |
|---|---|---:|---:|---:|---:|
| eac4_reanalysis_targets | reanalysis_research | 117,990 | 0 | 0 | 117,990 |
| eac4_reanalysis_weather | reanalysis_research | 884,925 | 0 | 0 | 884,925 |
| cams_global_forecast_20261110_20261117_v3_forecast_panel | forecast_emulation_research | 1,664 | 0 | 0 | 1,664 |
| cams_global_forecast_20261118_20261125_v1_forecast_panel | forecast_emulation_research | 1,664 | 0 | 0 | 1,664 |
| openaq_station_pm25 | observation_supervised | 20,116 | 0 | 0 | 20,116 |

## Gate findings

### eac4_reanalysis_targets
- lineage.manifest_id: 0
- lineage.raw_sha256: 117,990
- quality_status: 0
- record_role: 0
- retrieved_at_utc: 117,990
- source_cohort_id: 0
- source_name: 0
- source_product: 0
- source_record_id: 0
- spatial_support_type: 0
- target_semantics: 0
- unit: 0
- valid_time_utc: 0
- value: 0
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required

### eac4_reanalysis_weather
- lineage.manifest_id: 0
- lineage.raw_sha256: 884,925
- quality_status: 0
- record_role: 0
- retrieved_at_utc: 884,925
- source_cohort_id: 0
- source_name: 0
- source_product: 0
- source_record_id: 0
- spatial_support_type: 0
- target_semantics: 0
- unit: 0
- valid_time_utc: 0
- value: 0
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required

### cams_global_forecast_20261110_20261117_v3_forecast_panel
- forecast.available_at_utc: 1,664
- forecast.model_run_id: 1,664
- forecast.retrieved_at_utc: 1,664
- lineage.manifest_id: 0
- lineage.raw_sha256: 1,664
- quality_status: 0
- record_role: 0
- retrieved_at_utc: 1,664
- source_cohort_id: 0
- source_name: 0
- source_product: 0
- source_record_id: 0
- spatial_support_type: 0
- target_semantics: 0
- unit: 0
- valid_time_utc: 0
- value: 0
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages

### cams_global_forecast_20261118_20261125_v1_forecast_panel
- forecast.available_at_utc: 1,664
- forecast.model_run_id: 1,664
- forecast.retrieved_at_utc: 1,664
- lineage.manifest_id: 0
- lineage.raw_sha256: 1,664
- quality_status: 0
- record_role: 0
- retrieved_at_utc: 1,664
- source_cohort_id: 0
- source_name: 0
- source_product: 0
- source_record_id: 0
- spatial_support_type: 0
- target_semantics: 0
- unit: 0
- valid_time_utc: 0
- value: 0
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required; model_run_id is required for forecast vintages

### openaq_station_pm25
- lineage.manifest_id: 0
- lineage.raw_sha256: 20,116
- quality_status: 0
- record_role: 0
- retrieved_at_utc: 20,116
- source_cohort_id: 0
- source_name: 0
- source_product: 0
- source_record_id: 0
- spatial_support_type: 0
- station.retrieved_at_utc: 20,116
- station.sensor_qa_not_approved: 20,116
- target_semantics: 0
- unit: 0
- valid_time_utc: 0
- value: 0
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required
- Sample contract error: Invalid source-vintage record: retrieved_at_utc is required; lineage.raw_sha256 is required


## Metadata-only source panels

| Panel | Rows | Retrieved | Verified available | Run ID | Usable unit | Raw response SHA | HTTP bound | Run bound | Blocking reason |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| cams_global_analysis_diagnostic | 7,128 | 0 | 0 | 0 | 7,128 | 0 | 0 | 0 | analysis product, not a forecast vintage or independent station label |
| capmas_governorate_dimension | 27 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | geography reference only; not a pollution predictor or label |
| eac4_additional_single_level | 473,688 | 0 | 0 | 0 | 473,688 | 0 | 0 | 0 | retrospective EAC4 auxiliary products; no exact source-vintage availability at prediction origin |
| eac4_additional_trace_gases_level60 | 296,055 | 0 | 0 | 0 | 296,055 | 0 | 0 | 0 | retrospective EAC4; model-level-60 mixing ratios; no exact UTC interval or retrieval timestamp |
| eac4_reanalysis_3hourly_fused_research_matrix | 157,896 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | retrospective reanalysis; fused matrix does not preserve independent source response-vintage metadata |
| eac4_reanalysis_3hourly_single_level | 1,263,168 | 0 | 0 | 0 | 1,263,168 | 0 | 0 | 0 | retrospective EAC4 auxiliary products; no point-in-time availability evidence |
| eac4_reanalysis_3hourly_targets | 315,792 | 0 | 0 | 0 | 315,792 | 0 | 0 | 0 | retrospective EAC4 targets; reanalysis is not operational forecast-vintage evidence |
| eac4_reanalysis_3hourly_trace_gases_level60 | 789,480 | 0 | 0 | 0 | 789,480 | 0 | 0 | 0 | model-level-60 trace gases; not surface concentrations and no point-in-time availability evidence |
| open_meteo_air_quality_bronze | 1,258,572 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | provider run identity and availability are unverified; raw response lineage and units are incomplete |
| open_meteo_weather_bronze | 974,010 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | provider run identity and availability are unverified; raw response lineage and units are incomplete |
| openaq_cams_eac4_cross_source_diagnostics | 9,767 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | station/grid comparison is diagnostic only; spatial support is not ground-truth equivalent |
| openaq_measurements_bronze | 1,022 | 7 | 0 | 0 | 1,022 | 7 | 7 | 0 | only a small subset has exact measurement, sensor-catalogue and location-catalogue response lineage; historical rows lack retrieval evidence, provider availability is unverified, and sensor/coordinate QA and national spatial support remain unapproved |
| openaq_pm25_horizon_feature_snapshot | 14,912 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | derived features require source-level requalification and temporal lineage review |
| openaq_station_weather | 162 | 0 | 0 | 0 | 162 | 0 | 0 | 0 | station weather is not an independent pollution label |

## OpenAQ v8 exact-response lineage detail

- OpenAQ Bronze rows with retrieval timestamps: 7 / 1,022.
- Rows with exact measurement response hashes: 7.
- Rows with exact HTTP response binding: 7.
- Rows with complete measurement + sensor + location catalogue response lineage: 7.
- Rows retaining sensor-catalogue response hashes: 7.
- Rows retaining location-catalogue response hashes: 7.
- These seven rows are newly ingested; the remaining historical rows still have no response-bound retrieval evidence.
- Provider availability remains unverified, and no station measurement is promoted to an ML label.
## Interpretation

Adapters preserve source identity, semantics, timestamps, spatial support and lineage. The source_artifact_sha256 field is preserved separately and is not assumed to be the raw source-byte checksum; canonical lineage.raw_sha256 remains null unless an explicit raw_sha256 field is present. Missing retrieval timestamps, availability evidence and response-bound run IDs remain null. All canonical records are blocked staging artifacts, not approved training rows.

OpenAQ v8 Bronze has exact-response retrieval/catalogue lineage for seven new rows, but 1,015 historical rows lack it; provider availability remains unverified and station QA/spatial representativeness remain unresolved. EAC4 remains retrospective reanalysis. CAMS forecast values remain model references, not independent labels. No source was promoted.
