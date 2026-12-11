# Repository Architecture Reorganization — 2026-12-11

## Result

The root now exposes the approved 12-layer EAQI architecture as navigable folders. Each layer and functional subfolder has a README linking to its authoritative implementation, configuration, data or evidence path.

The documentation-only `kafka/` folder was moved to `03_Data_Transport/Kafka/`. Its existing `config/`, `schemas/` and `topics/` README files were preserved. The active local broker is configured by root `docker-compose.yml`; production transport remains Azure Event Hubs.

A root `tests/README.md` was added as a test navigation entry point. Executable test suites were not moved.

## Why runtime source paths were preserved

The project has path-sensitive dependencies:
- Docker Compose bind mounts `airflow/dags`, `monitoring/notifications`, Streamlit files, PostgreSQL assets and local data paths.
- Dockerfiles copy from `spark/`, `streamlit/`, `ml/`, `ingestion/` and `infra/docker/`.
- Python imports and pytest configuration depend on `ingestion/`, `ml/`, `monitoring/`, `spark/`, `streamlit/`, `testing/` and `postgres/`.
- Airflow expects the current DAG directory.
- Current Databricks Workspace notebooks reference `/Workspace/Shared/eaqi/spark`; the cloud Bronze job has a separate notebook route.
- Stateful Spark checkpoints must not be reset or silently migrated during folder cleanup.

Moving those active paths as a filesystem-only task would not meet the requirement that the project continue running. The architecture folders are therefore the canonical navigation layer, while established runtime paths remain the source of executable truth. No Python package, Docker build context, Compose bind mount, Airflow DAG, Databricks Job ID, Workspace path, storage path, Delta table, checkpoint, model artifact or dataset was relocated.

## Files changed by this reorganization

- Added the 12 numbered architecture folders and their layer/sub-layer README navigation files.
- Moved documentation-only `kafka/` to `03_Data_Transport/Kafka/`.
- Added `tests/README.md` without changing pytest testpaths.
- Updated root `README.md` and `docs/PROJECT_MAP.md`.
- Added this record.

## Validation performed

- Architecture navigation links: **148 checked, all resolve**.
- `python -m pytest -q`: **682 passed, 13 skipped**, one non-blocking joblib CPU-detection warning.
- `ruff check .`: **passed**.
- `docker compose config --quiet`: **passed**.
- `az bicep build --file infra/azure/main.bicep --stdout`: **passed**.
- Existing Docker services remained running; Airflow API, Streamlit and Operations dashboard returned HTTP 200.

These checks cover local code and configuration. They do not guarantee every cloud resource, Workspace notebook or future scheduled pipeline will remain healthy. No service was restarted, no Databricks Job/compute was started, and no Azure deployment was performed.
