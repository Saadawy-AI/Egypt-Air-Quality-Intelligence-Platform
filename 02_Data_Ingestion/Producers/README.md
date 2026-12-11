# Producers

Kafka/Event Hubs producers and common ingestion pipeline orchestration.

## Current implementation

- [ingestion/producers/](../../ingestion/producers/)
- [ingestion/common/](../../ingestion/common/)
- [ingestion/publishers/](../../ingestion/publishers/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
