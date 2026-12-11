# CI CD

GitHub Actions lint, regression, Compose model and Bicep validation.

## Current implementation

- [.github/workflows/ci.yml](../../.github/workflows/ci.yml)

## Compatibility boundary

The linked implementation is intentionally kept at its current path. Do not move or rename it without updating Python imports, Docker build contexts and bind mounts, Airflow DAG paths, CI/test configuration, Databricks Workspace references and relevant tests together.
