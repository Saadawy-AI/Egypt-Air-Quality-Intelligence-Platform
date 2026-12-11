# Open-Meteo

Air-quality and weather clients. CAMS Global domain selection is configured through the Open-Meteo adapter.

## Current implementation

- [ingestion/open_meteo_air_quality/](../../ingestion/open_meteo_air_quality/)
- [ingestion/open_meteo_weather/](../../ingestion/open_meteo_weather/)
- [ingestion/common/open_meteo_pipeline.py](../../ingestion/common/open_meteo_pipeline.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
