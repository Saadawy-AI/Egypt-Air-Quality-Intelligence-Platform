# EAQI Multi-Source Panel Build — v9 OpenAQ Coordinate QA Refresh

- Baseline: v8; all non-Bronze panels copied and checksum-verified.
- Live source: OpenAQ API v3; 4 Egypt locations inspected, 7 normalized measurements validated, 0 rejected.
- Kafka: 7/7 events acknowledged on local topic `openaq-measurements`.
- Local Spark Bronze: 7 Parquet rows in the 2026-12-10 partition; file SHA-256 verified against the copied host mirror.
- OpenAQ records include exact measurement, sensor-catalogue, and location-catalogue HTTP response descriptors.
- OpenAQ Bronze panels carry a derived, non-correcting governorate-centroid coordinate anomaly screen; this is not a point-in-polygon assignment or label-quality approval.
- Retrieval timestamps and raw response SHA-256 values are observed; provider availability is still unverified.
- Potential latitude/longitude axis conflicts are explicitly flagged; no source coordinates are swapped or repaired.
- OpenAQ station rows remain reference-only pending sensor QA, units, averaging-period, temporal and spatial support checks.

## Updated panel details

- open_meteo_air_quality_bronze: 1258572 variable-level raw events; 3 synthetic/test events; 18 unreadable Parquet files
- open_meteo_weather_bronze: 974010 variable-level raw events; 0 synthetic/test events; 2 unreadable Parquet files
- openaq_measurements_bronze: 1022 variable-level raw events; 0 synthetic/test events; 2 unreadable Parquet files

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
- lineage_complete: 0
- sensor_catalogue_response_hashes_present: 0
- location_catalogue_response_hashes_present: 0
- coordinate_qa_rows: 0
- potential_axis_swap_rows: 0
- coordinate_qa_centroid_compatible_rows: 0

### open_meteo_weather_bronze
- rows: 974,010
- retrieved_at_present: 0
- availability_verified: 0
- model_run_id_present: 0
- raw_sha256_present: 0
- usable_unit_present: 0
- http_response_bound: 0
- provider_run_bound: 0
- lineage_complete: 0
- sensor_catalogue_response_hashes_present: 0
- location_catalogue_response_hashes_present: 0
- coordinate_qa_rows: 0
- potential_axis_swap_rows: 0
- coordinate_qa_centroid_compatible_rows: 0

### openaq_measurements_bronze
- rows: 1,022
- retrieved_at_present: 7
- availability_verified: 0
- model_run_id_present: 0
- raw_sha256_present: 7
- usable_unit_present: 1,022
- http_response_bound: 7
- provider_run_bound: 0
- lineage_complete: 7
- sensor_catalogue_response_hashes_present: 7
- location_catalogue_response_hashes_present: 7
- coordinate_qa_rows: 1,022
- potential_axis_swap_rows: 8
- coordinate_qa_centroid_compatible_rows: 48

## Non-actions

- No Open-Meteo API request.
- No Airflow DAG or scheduler execution.
- No Azure Event Hubs, Databricks jobs, paid compute, or cloud deployment.
- No ML model training/tuning, model registry, or ML Gold publication.
- No Git commit or push.

Panel count: 19.
Generated at: 2026-12-10T15:05:37.905009+00:00.
