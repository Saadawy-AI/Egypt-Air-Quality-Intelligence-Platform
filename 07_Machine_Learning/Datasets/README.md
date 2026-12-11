# Datasets

Historical/source qualification datasets and reproducible cohort builders; generated datasets remain outside Git.

## Current implementation

- [07_Machine_Learning/Evaluation/](../../07_Machine_Learning/Evaluation/)
- [data/staging/research/](../../data/staging/research/)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
