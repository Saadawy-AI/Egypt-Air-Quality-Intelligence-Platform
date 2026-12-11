# EAQI Multi-Source PIT Readiness Audit

- Registered panels audited: 19
- Total panel rows (non-additive; source panels overlap): 6,588,038
- PIT-ready rows: **0**
- Decision: **no multi-source panel is approved for operational as-of joins or new model training**.

| Panel | Family | Rows | Retrieved field | Available field | Verified available | Run ID | PIT flag |
|---|---|---:|---:|---:|---:|---:|---:|
| eac4_reanalysis_targets | CAMS_EAC4_REANALYSIS | 117,990 | 0 | 0 | 0 | 0 | 0 |
| eac4_reanalysis_weather | CAMS_EAC4_REANALYSIS | 884,925 | 0 | 0 | 0 | 0 | 0 |
| eac4_additional_single_level | CAMS_EAC4_REANALYSIS | 473,688 | 0 | 0 | 0 | 0 | 0 |
| eac4_additional_trace_gases_level60 | CAMS_EAC4_REANALYSIS | 296,055 | 0 | 0 | 0 | 0 | 0 |
| eac4_reanalysis_3hourly_targets | CAMS_EAC4_REANALYSIS | 315,792 | 0 | 0 | 0 | 0 | 0 |
| eac4_reanalysis_3hourly_single_level | CAMS_EAC4_REANALYSIS | 1,263,168 | 0 | 0 | 0 | 0 | 0 |
| eac4_reanalysis_3hourly_trace_gases_level60 | CAMS_EAC4_REANALYSIS | 789,480 | 0 | 0 | 0 | 0 | 0 |
| eac4_reanalysis_3hourly_fused_research_matrix | CAMS_EAC4_REANALYSIS | 157,896 | 0 | 0 | 0 | 0 | 0 |
| cams_global_forecast_20261110_20261117_v3_forecast_panel | CAMS_GLOBAL_FORECAST | 1,664 | 0 | 0 | 0 | 0 | 0 |
| cams_global_forecast_20261118_20261125_v1_forecast_panel | CAMS_GLOBAL_FORECAST | 1,664 | 0 | 0 | 0 | 0 | 0 |
| cams_global_analysis_diagnostic | CAMS_GLOBAL_ANALYSIS | 7,128 | 0 | 0 | 0 | 0 | 0 |
| openaq_station_pm25 | OPENAQ_STATION | 20,116 | 0 | 20,116 | 0 | 0 | 0 |
| openaq_measurements_bronze | OPENAQ_STATION | 1,022 | 7 | 0 | 0 | 0 | 0 |
| openaq_station_weather | OPENAQ_STATION_WEATHER | 162 | 0 | 162 | 0 | 0 | 0 |
| openaq_pm25_horizon_feature_snapshot | OPENAQ_DERIVED | 14,912 | 0 | 0 | 0 | 0 | 0 |
| open_meteo_air_quality_bronze | OPEN_METEO_AIR_QUALITY | 1,258,572 | 0 | 0 | 0 | 0 | 0 |
| open_meteo_weather_bronze | OPEN_METEO_WEATHER | 974,010 | 0 | 0 | 0 | 0 | 0 |
| capmas_governorate_dimension | CAPMAS_GEOGRAPHY | 27 | 0 | 0 | 0 | 0 | 0 |
| openaq_cams_eac4_cross_source_diagnostics | CROSS_SOURCE_DIAGNOSTIC | 9,767 | 0 | 0 | 0 | 0 | 0 |

## Blocking reasons

### eac4_reanalysis_targets
- retrospective_reanalysis_not_operational_forecast_vintage

### eac4_reanalysis_weather
- retrospective_reanalysis_not_operational_forecast_vintage

### eac4_additional_single_level
- retrospective_reanalysis_not_operational_forecast_vintage

### eac4_additional_trace_gases_level60
- retrospective_reanalysis_not_operational_forecast_vintage

### eac4_reanalysis_3hourly_targets
- retrospective_reanalysis_not_operational_forecast_vintage

### eac4_reanalysis_3hourly_single_level
- retrospective_reanalysis_not_operational_forecast_vintage

### eac4_reanalysis_3hourly_trace_gases_level60
- retrospective_reanalysis_not_operational_forecast_vintage

### eac4_reanalysis_3hourly_fused_research_matrix
- retrospective_reanalysis_not_operational_forecast_vintage

### cams_global_forecast_20261110_20261117_v3_forecast_panel
- retrieval_timestamp_missing_for_some_or_all_rows
- provider_availability_timestamp_not_verified_for_all_rows
- availability_not_verified_for_all_rows
- response_bound_model_run_id_missing_for_some_or_all_rows

### cams_global_forecast_20261118_20261125_v1_forecast_panel
- retrieval_timestamp_missing_for_some_or_all_rows
- provider_availability_timestamp_not_verified_for_all_rows
- availability_not_verified_for_all_rows
- response_bound_model_run_id_missing_for_some_or_all_rows

### cams_global_analysis_diagnostic
- analysis_product_not_forecast_vintage

### openaq_station_pm25
- source_retrieval_timestamp_missing_for_some_or_all_rows
- observation_availability_timestamp_not_verified_for_all_rows
- station_sensor_and_coordinate_qa_not_approved
- station_point_support_not_national_governorate_support

### openaq_measurements_bronze
- source_retrieval_timestamp_missing_for_some_or_all_rows
- observation_availability_timestamp_not_verified_for_all_rows
- station_sensor_and_coordinate_qa_not_approved
- station_point_support_not_national_governorate_support

### openaq_station_weather
- station_weather_is_not_an_independent_pollution_label

### openaq_pm25_horizon_feature_snapshot
- derived_features_require_source_level_requalification

### open_meteo_air_quality_bronze
- retrieval_timestamp_missing_for_some_or_all_rows
- provider_availability_timestamp_not_verified_for_all_rows
- availability_not_verified_for_all_rows
- response_bound_model_run_id_missing_for_some_or_all_rows
- current_archive_does_not_bind_model_metadata_to_exact_response

### open_meteo_weather_bronze
- retrieval_timestamp_missing_for_some_or_all_rows
- provider_availability_timestamp_not_verified_for_all_rows
- availability_not_verified_for_all_rows
- response_bound_model_run_id_missing_for_some_or_all_rows
- weather_provider_run_metadata_not_supplied

### capmas_governorate_dimension
- geography_dimension_is_join_metadata_not_a_predictor_or_label

### openaq_cams_eac4_cross_source_diagnostics
- diagnostic_pairings_are_not_training_labels

## Interpretation

Panel row totals are not independent observations: several panels are alternate grains, derived views, or overlapping representations of the same source records. No cross-source join was performed. Missing timestamps, provider run IDs, or availability evidence were not inferred. CAMS EAC4 and CAMS Analysis remain retrospective/diagnostic products; OpenAQ remains sparse station-point evidence; CAMS Forecast and Open-Meteo remain PIT-blocked until response-bound provider lineage is proven.

No model fitting, tuning, cloud action, deployment, registry write, Git commit, or push occurred.
