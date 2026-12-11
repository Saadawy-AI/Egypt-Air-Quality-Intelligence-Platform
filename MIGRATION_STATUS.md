# EAQI v2 Migration Status

## Snapshot provenance

- Source repository: `Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform`
- Source branch at snapshot: `audit/streamlit-platform-hardening-2026-12-11`
- Source HEAD at snapshot: `2e65114a2fb74d07dd85194d09472cdbe2395940`
- Snapshot includes tracked files and non-ignored working-tree additions/modifications as of 2026-12-11.
- 952 project files were copied into the independent v2 workspace.
- Local secrets, environment files (except `.env.example`), credentials, certificates, `.git`, virtual environments, caches, and ignored runtime data were excluded.
- The original repository was not modified by the copy operation.

## Completed physical subsystem migrations

Moved executable test suites:
- `testing/unit/` -> `tests/unit/`
- `testing/integration/` -> `tests/integration/`
- `testing/acceptance/` -> `tests/acceptance/`
- `testing/end_to_end/` -> `tests/end_to_end/`
- `testing/performance/` -> `tests/performance/`
- `postgres/tests/` -> `tests/postgres/`

Updated dependent configuration and active references:
- `pytest.ini` test discovery now points to `tests/unit` and `tests/postgres`.
- `docker-compose.spark-test.yml` command and read-only volume now point to `tests/`.
- `docker-compose.devtools.yml` read-only test mount now points to `tests/`.
- VS Code task paths, maintenance scripts, root README, project map, active platform guide, ML evaluation guide, data-template guide, and numbered architecture READMEs updated.
- Historical dated reports retain their original path strings as historical evidence, not current executable paths.

## Completed physical migration: Control API

- Moved `control_api/` to `09_Consumption/APIs/control_api/`.
- Updated the main Compose build context and developer-container bind mount.
- Updated `scripts/configure_source_control.py`, API regression-test file resolution, root README navigation, and the APIs layer README.
- Kept the Dockerfile beside `app.py`, preserving its relative `COPY app.py` contract.

## Validation evidence

| Check | Result | Scope |
|---|---|---|
| Pytest | 693 passed, 16 skipped | Full suite after test and API migrations on Windows/Anaconda Python 3.13.5 |
| Ruff | Passed | `ruff check .` |
| Docker Compose | Passed | Main Compose and Spark test overlay config validation; no containers started |
| Spark test overlay path | Updated | Config points to `tests/unit/spark_jobs` and mounts `./tests` |
| API regression tests | 5 passed | `tests/unit/control_api/test_app.py` |
| API package build context | Updated | Compose points to `09_Consumption/APIs/control_api`; no image build or container start |
| Ruff formatting | Passed | `ruff format --check streamlit/ tests/unit/control_api` |
| Control API regression tests | 5 passed | `tests/unit/control_api/test_app.py` after package relocation |
| API Docker build context | Updated | Compose points to `09_Consumption/APIs/control_api`; image not built or started |
| Git working tree | Pending commit | Migration changes staged for review/commit |

The test run required CI-only placeholder values for both Kafka SASL environment variables because the local ignored `.env` file contains a placeholder password but no username. No secret values were printed or committed. Sixteen tests were skipped for the documented reasons: Spark-in-Docker execution, isolated PostgreSQL DSN, and absent git-ignored research artifacts. One non-blocking joblib physical-core detection warning occurred.

## Current repository state

- Local v2 repository: branch `main`, independent of the legacy repository.
- Baseline commit: `b4630b96dad545775fb92baa1420b876373185b7`.
- Migration-map/test-portability commit: `3ff0ac8`.
- Baseline validation documentation commit: `effcad7`.
- The approved 12-layer directory skeleton exists.
- Test suites are physically consolidated under tests/.
- The control API is physically migrated to 09_Consumption/APIs/control_api/.
- The test-subsystem migration is committed as c9d2e8d; the API migration is validated locally and awaiting its commit.
- Remaining runtime packages (`ingestion/`, `spark/`, `airflow/`, `ml/`, `streamlit/`, `monitoring/`, `infra/`, and `postgres/`) have not yet been physically relocated.
- Local `.env` placeholders are ignored by Git and were used only for local Compose/test configuration.
- No v2 GitHub repository has been created or published yet.
- No Azure or Databricks deployment was performed.

## Remaining acceptance gates

1. Review the control API migration commit.
2. Complete dependency mapping and move each runtime subsystem into its approved layer, one subsystem at a time.
3. Update all Python imports, Dockerfiles, Compose mounts, Airflow DAG paths, CI workflows, Databricks packaging paths, scripts, and tests for each moved subsystem.
4. Reconcile local Spark code with Databricks Workspace code before any cloud upload or job-path change.
5. Run local Docker integration tests and verify all Streamlit/API endpoints.
6. Run cloud Azure/Databricks validation and a complete source-to-dashboard end-to-end test.
7. Complete rollback/recovery validation and obtain explicit production approval.
8. Publish the v2 repository and only then consider archiving the legacy repository. Do not delete the legacy repository during migration.

This repository remains a migration staging workspace, not yet production-ready or a replacement for the legacy repository.
