# Training

Research trainers and explicit release-approval gates. Airflow ML orchestration remains gated/manual.

## Current implementation

- [07_Machine_Learning/Training/](../../07_Machine_Learning/Training/)
- [05_Orchestration/Airflow/dags/eaqi_databricks_ml.py](../../05_Orchestration/Airflow/dags/eaqi_databricks_ml.py)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
