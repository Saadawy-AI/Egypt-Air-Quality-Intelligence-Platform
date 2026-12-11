# EAQI v2 Migration Status

## Snapshot provenance

- Source repository: `Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform`
- Source branch: `audit/streamlit-platform-hardening-2026-12-11`
- Source HEAD at snapshot: `2e65114a2fb74d07dd85194d09472cdbe2395940`
- Snapshot includes tracked files and non-ignored working-tree additions/modifications as of 2026-12-11.
- 952 project files were copied; `MIGRATION_STATUS.md` was added in the v2 workspace.
- Local secrets, environment files (except `.env.example`), credentials, certificates, `.git`, virtual environments, caches, and ignored runtime data were excluded.
- The original repository and its working tree were not modified by the copy operation.

## Local baseline validation (pre-physical-migration)

| Check | Result | Scope |
|---|---|---|
| Python unit tests | 693 passed, 16 skipped | Current copied layout; Windows/Anaconda Python 3.13.5 |
| Ruff | Passed | `ruff check .` |
| Docker Compose config | Passed | `docker compose config --quiet`, using local gitignored placeholder env files; no containers started |
| Azure Bicep build | Passed | `az bicep build --file infra/azure/main.bicep --stdout` |

One non-blocking joblib physical-core detection warning occurred during pytest. Skipped tests are documented in pytest output and include Spark-in-Docker, isolated PostgreSQL, and absent git-ignored research artifacts.

## Current state

- The v2 local repository is initialized on branch `main` with a clean Git working tree.
- Baseline commit: `b4630b96dad545775fb92baa1420b876373185b7`.
- Migration/test portability commit: `3ff0ac8`.
- The approved 12-layer directory skeleton is present, but the runtime packages still remain at their legacy root paths. Physical subsystem migration has not yet been completed.
- Local `.env` placeholders were created only to validate Compose interpolation. They are ignored by Git and contain no production credentials.
- GitHub v2 repository creation and initial push are pending; no new remote repository has been published yet.

## Remaining acceptance gates

1. Create the new GitHub repository and push this staging baseline privately.
2. Complete dependency mapping and move runtime packages into the approved layer folders.
3. Update all Python imports, Dockerfiles, Compose mounts, Airflow DAG paths, CI workflows, Databricks packaging paths, scripts, and tests.
4. Reconcile local Spark code with Databricks Workspace code before cloud deployment changes.
5. Run local Docker integration tests and verify all Streamlit/API endpoints.
6. Run cloud Azure/Databricks validation and a complete source-to-dashboard end-to-end test.
7. Complete rollback/recovery validation and obtain explicit production approval.
8. Only then archive the old repository; do not delete it during migration.

This repository is a migration staging workspace, not yet production-ready or a replacement for the legacy repository.
