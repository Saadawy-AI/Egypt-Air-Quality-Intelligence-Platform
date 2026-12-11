# Silver Storage

Validated/normalized Delta outputs in the cloud lakehouse, plus local Silver development code. No separate local `data/silver/` directory was present during this inventory.

## Current implementation

- [spark/silver/](../../spark/silver/)
- [infra/azure/](../../infra/azure/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
