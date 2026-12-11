# Forecasts Data

Research forecast panels/vintages and candidate outputs. No operational Forecast Gold snapshot or daily release schedule was verified.

## Current implementation

- [data/processed/current_research_forecasts/](../../data/processed/current_research_forecasts/)
- [data/staging/research/](../../data/staging/research/)
- [07_Machine_Learning/Inference/](../../07_Machine_Learning/Inference/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
