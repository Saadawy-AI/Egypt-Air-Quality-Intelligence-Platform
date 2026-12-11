# Egyptian Sources

Egyptian geography and official-source intake templates. Catalog registration does not imply a live feed or eligible station labels.

## Current implementation

- [data/reference/](../../data/reference/)
- [06_Lakehouse_Storage/Data_Contracts/official_station_reference/](../../06_Lakehouse_Storage/Data_Contracts/official_station_reference/)
- [ingestion/sources/catalog.json](../../ingestion/sources/catalog.json)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
