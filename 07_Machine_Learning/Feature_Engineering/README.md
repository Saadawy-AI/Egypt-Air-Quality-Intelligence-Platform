# Feature Engineering

Point-in-time joins, temporal/source-vintage alignment and feature construction.

## Current implementation

- [07_Machine_Learning/Evaluation/multisource_asof_join.py](../../07_Machine_Learning/Evaluation/multisource_asof_join.py)
- [07_Machine_Learning/Evaluation/build_eac4_research_feature_candidate.py](../../07_Machine_Learning/Evaluation/build_eac4_research_feature_candidate.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
