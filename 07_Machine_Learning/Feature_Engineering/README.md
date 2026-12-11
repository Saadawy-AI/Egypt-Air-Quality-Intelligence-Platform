# Feature Engineering

Point-in-time joins, temporal/source-vintage alignment and feature construction.

## Current implementation

- [ml/evaluation/multisource_asof_join.py](../../ml/evaluation/multisource_asof_join.py)
- [ml/evaluation/build_eac4_research_feature_candidate.py](../../ml/evaluation/build_eac4_research_feature_candidate.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
