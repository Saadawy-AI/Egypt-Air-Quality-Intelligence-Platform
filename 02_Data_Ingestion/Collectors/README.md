# Collectors

Provider clients and historical/backfill collection entry points.

## Current implementation

- [ingestion/openaq/client.py](../../ingestion/openaq/client.py)
- [ingestion/open_meteo_air_quality/client.py](../../ingestion/open_meteo_air_quality/client.py)
- [ingestion/open_meteo_weather/client.py](../../ingestion/open_meteo_weather/client.py)
- [ingestion/backfill_openaq.py](../../ingestion/backfill_openaq.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
