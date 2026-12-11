# EAQI Multi-Source Panel Build — v5 Bronze Response-Lineage Refresh

- Baseline: v4 panel registry and all non-Bronze panels copied unchanged.
- Updated: Open-Meteo AQ, Open-Meteo Weather, and OpenAQ Bronze event panels.
- Bronze event transformation is streamed in 5,000-record Arrow batches.
- Provider availability is verified only when provider run metadata is bound to the exact response and available by retrieval time.
- Ingestion timestamps are retained separately and never substituted for provider availability.
- Raw HTTP response SHA-256 is retained only when captured from exact response bytes.

## Updated panel details

- open_meteo_air_quality_bronze: 1258572 variable-level raw events; 3 synthetic/test events; 18 unreadable Parquet files
- open_meteo_weather_bronze: 974010 variable-level raw events; 0 synthetic/test events; 2 unreadable Parquet files
- openaq_measurements_bronze: 1015 variable-level raw events; 0 synthetic/test events; 2 unreadable Parquet files

## Source-vintage evidence

### open_meteo_air_quality_bronze
- rows: 1,258,572
- retrieved_at_present: 0
- availability_verified: 0
- model_run_id_present: 0
- raw_sha256_present: 0
- usable_unit_present: 0
- http_response_bound: 0
- provider_run_bound: 0

### open_meteo_weather_bronze
- rows: 974,010
- retrieved_at_present: 0
- availability_verified: 0
- model_run_id_present: 0
- raw_sha256_present: 0
- usable_unit_present: 0
- http_response_bound: 0
- provider_run_bound: 0

### openaq_measurements_bronze
- rows: 1,015
- retrieved_at_present: 0
- availability_verified: 0
- model_run_id_present: 0
- raw_sha256_present: 0
- usable_unit_present: 1,015
- http_response_bound: 0
- provider_run_bound: 0

## Non-actions

- No new source data was fetched.
- No model training or tuning.
- No Databricks/Azure job, paid compute, or deployment.
- No Git commit or push.

Panel count: 19.
Generated at: 2026-12-10T13:14:27.650394+00:00.

- Unreadable Bronze Parquet files skipped: 22; exact paths and errors are retained in panel_manifest.json.
