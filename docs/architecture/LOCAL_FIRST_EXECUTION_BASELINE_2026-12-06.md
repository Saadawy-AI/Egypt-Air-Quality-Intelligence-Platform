# Local-First Execution Baseline
Date: 2026-12-06
Status: **LOCAL-FIRST — ACTIVE WORKING MODE**

> Update 2026-12-07: the owner approved the [target architecture](TARGET_ARCHITECTURE_APPROVED_2026-12-07.md). Azure design, IaC and code-adaptation work is back in scope; paid deployments still need explicit approval. The operational safety rules in section 5 remain in force.

## 1. Scope decision
The project owner requested that all current development, integration, processing, serving, and validation work remain on the local machine for now. Azure work is deferred. Do not run Azure CLI deployments, provision or modify Azure resources, write to ADLS, or cut over any service to Azure until the owner explicitly reopens that workstream.

This is a local execution baseline, not a claim that every end-to-end runtime test has passed.

## 2. Local target architecture
- Docker Desktop / Docker Compose is the local runtime boundary.
- Kafka is the local event broker for development and integration testing.
- Spark Master/Worker execute Bronze, Silver, and legacy Gold streaming jobs locally.
- Bronze stores raw ingested source data; Silver stores validated/conformed streaming outputs and is the source for the future dimensional DWH build; Gold stores existing analytics outputs and future ML/analytics products.
- A dedicated local `project_data` named volume currently mounts at `/opt/project-data`; expected directories include `bronze/`, `silver/`, `gold/`, and `checkpoints/`. Keep checkpoint state separate from business datasets within that volume.
- OLTP and OLAP remain separate PostgreSQL containers, databases, credentials, and private Docker networks. Never merge them.
- Airflow runs locally with its own metadata PostgreSQL and Redis/Celery components and separate task queues/workers.
- Streamlit analytics and operations interfaces remain local services.
- ML training and candidate artifacts remain local; candidate training does not imply production deployment.
- GitHub remains source control/CI only; no Git history or branch operations are part of this baseline.

## 3. Compose inventory captured
`docker-compose.yml` parses successfully with `docker compose config -q` and declares 32 services, including separate OLTP/OLAP PostgreSQL, Kafka, Spark master/worker and Bronze/Silver/Gold jobs, Airflow API/scheduler/DAG processor/triggerer and three Celery workers, two Streamlit apps, ingestion bootstrap, ML trainer profile, monitoring, backup, and control-plane services.

Named volumes declared: `airflow_meta_postgres_data`, `airflow_redis_data`, `postgres_data`, `olap_postgres_data`, `kafka_data`, `ml_candidates`, `project_data`.

Optional profiles currently declared: `bootstrap` for the ingestion one-shot service and `ml` for the ML trainer. The compose file also contains the staged Celery override file `docker-compose.airflow-celery-staged.yml`; do not apply it without a separate compatibility and runtime check.

## 4. Local data contracts carried forward
- Bronze = raw source data.
- Silver = conformed warehouse layer; canonical DWH target uses Parquet + Snappy, UTC event timestamps, UTC year/month fact partitions, explicit versioned schemas, quality gates, deterministic idempotent batch IDs, and manifest-last publication.
- Gold = ML and analytics products, with separate product families for features, ML predictions, evaluations, and analytics. Provider forecasts must remain distinct from ML predictions.
- CSV is for interchange/export/debugging, not canonical DWH storage.
- OLTP and OLAP remain completely independent.
- No Wokwi or IoT simulation components are in scope.

These are target contracts. Existing streaming Silver/Gold jobs are legacy/current implementations and must not be silently renamed or replaced until the local DWH/Gold implementation is built, parity-tested, and approved.

## 5. Operational safety rules
- Never run `docker compose down -v`, `docker volume rm`, prune commands, or destructive database reset commands.
- Do not remove or recreate named volumes, Kafka data, PostgreSQL data, Spark checkpoints, model artifacts, or backups.
- Do not stop the current pipeline merely to make the target architecture look cleaner.
- Do not expose database ports publicly; retain the private OLTP and OLAP network boundaries.
- Do not print `.env` or secret-bearing env files. Keep secrets in ignored local env files and `.env.example` limited to placeholders.
- No production data rewrite while implementing contracts; use isolated versioned local paths and temporary test datasets.
- No Git commit/push/reset/checkout/clean.
- No Azure CLI or cloud-side operation while local-first mode is active.

## 6. Initial verification results
- `docker compose config -q`: PASS.
- `git diff --check`: PASS; only line-ending conversion warnings were reported.
- `scripts/verify_dwh_pre_schema_contracts.py`: preparation artifacts PASS; `SCHEMA_FREEZE_GO=NO` due to unresolved semantic/licensing/provenance/source-registry and identity blockers.
- Docker runtime status could not yet be confirmed: `docker compose ps` and `docker info` did not return within the Remote Desktop Commander execution window. This is an outstanding runtime-observability issue, not evidence that containers are stopped.
- Unit test suite was started; its final result must be recorded after process completion.

## 7. Work sequence while Azure is deferred
1. Establish Docker Engine and existing Compose runtime health without restarting or recreating anything.
2. Validate OLTP/OLAP isolation, migrations, permissions, and read/write health independently.
3. Validate Kafka TLS/SASL, topics, producer/consumer connectivity, and retention.
4. Validate Spark Bronze -> Silver -> Gold streaming, checkpoints, DLQ, and replay behavior.
5. Validate Airflow DAG imports, schedules, task queues, retries, and a controlled end-to-end DAG run.
6. Validate Gold loader -> OLAP and Streamlit analytics/operations consumers.
7. Build the new dimensional Silver DWH and Gold product contracts locally in isolated versioned paths; do not alter the existing SQL schema or legacy paths without explicit approval.
8. Run full tests, data-quality checks, parity/reconciliation, recovery and resource/load tests.
9. Only after local acceptance, prepare a separate Azure migration plan. Azure remains out of scope until explicitly requested.

## 8. Current working-tree preservation
At the time of this baseline, the repository already contains extensive modified, deleted, and untracked files. These changes predate this local-first decision and are treated as user work. Preserve them exactly; do not reset, clean, checkout, restore, or overwrite them. The only intended addition from this decision is this documentation file and narrowly scoped follow-up fixes approved through evidence.


## 9. Follow-up execution attempt (2026-12-06)
### Docker Engine and runtime
- Docker CLI client is installed and responds (`Docker version 29.10.1`).
- Docker Desktop processes and both WSL2 distributions (`Ubuntu`, `docker-desktop`) are visible as running.
- The selected `desktop-linux` context resolves to `npipe:////./pipe/dockerDesktopLinuxEngine`.
- Engine-backed commands (`docker version` server negotiation, `docker info`, and `docker compose ps -a`) did not return within repeated Remote DC execution windows. WSL commands inside both distributions also did not return. Therefore daemon health, running container states, and volume existence/usage cannot currently be certified.
- No Docker Desktop restart, WSL shutdown, container stop/start, compose up/down, volume create/remove, or prune was performed. Existing data and services were left untouched.

### Static Compose / boundary review
- `docker-compose.yml` contains 32 services and passes `docker compose config -q`.
- OLTP and OLAP are separate PostgreSQL services with distinct named data volumes (`postgres_data`, `olap_postgres_data`), separate private internal networks, no published database ports, separate database names/users/env files, and disjoint schema ownership.
- Analytics Streamlit is OLAP-only; operations Streamlit is OLTP-only. The Gold loader is the explicit dual-database bridge and has separate `connect_oltp()` / `connect_olap()` functions. Unit contract tests cover these boundaries.
- Airflow uses its own metadata PostgreSQL and Redis services. Celery worker queues are separated into operations, OLAP, and backup; only the backup worker is designed as the dual-database bridge.
- Kafka configuration includes SASL username/password, TLS trust material, and authenticated broker endpoints in the Compose service environment. Runtime handshake, topic existence, ACL behavior, and producer/consumer round trips remain untested because the Docker Engine API is not responding.
- Spark Bronze/Silver/Gold drivers are defined as separate Compose services and mount the shared `project_data` volume. Bronze and Silver checkpoints are under `/opt/project-data/checkpoints/...`; quarantine and Gold DLQ are separate paths. Actual pipeline progress, checkpoint compatibility, replay and data reconciliation remain untested.
- `project_data` is declared as an external named volume `egypt-air-quality_project_data`; its actual presence and contents cannot be verified until Docker responds. Do not create or replace it blindly.

### Unit tests
- Pytest successfully collected 174 tests under `testing/unit`.
- The first full unit run reached approximately 94% progress but did not produce a final summary during the observation window; no PASS/FAIL result is claimed.
- A duplicate test invocation was terminated to avoid running two copies concurrently. The original test process was left running while the Spark tests initialized; its final result still needs retrieval.
- No test was skipped or marked passed based solely on collection.

### Acceptance matrix at this checkpoint
| Workstream | Status | Evidence / blocker |
|---|---|---|
| Docker Engine health | BLOCKED | CLI client responds; server/WSL calls hang |
| Containers and volumes | BLOCKED | Cannot query daemon; no changes made |
| OLTP/OLAP isolation | STATIC PASS | Compose contract and unit assertions; no live DB query |
| Kafka secure connectivity | CONFIGURED / RUNTIME BLOCKED | SASL/TLS configuration present; no handshake or message round trip |
| Spark Bronze -> Silver -> Gold | CONFIGURED / RUNTIME BLOCKED | Services and code paths exist; no live Spark/Kafka/data validation |
| Airflow DAGs | STATIC REVIEW ONLY | Compose topology and queue contract; no live DAG import/run |
| Gold loader and Streamlit | STATIC REVIEW ONLY | Separate DB connections and consumer boundaries; no live load/UI checks |
| Silver DWH and Gold ML contracts | DRAFT / NOT FROZEN | Existing streaming jobs are legacy; dimensional DWH and production ML products remain incomplete |
| End-to-End, DQ, Recovery | NOT RUN | Requires a responsive Docker Engine and verified local data/volumes |

### Safety decision
The next action must be to restore Docker/WSL responsiveness without destroying state, then inspect all containers and volumes before considering any restart. Do not proceed with Compose lifecycle commands until daemon access and current runtime state are established.


## 10. Additional local code and data validation
- `python -m compileall -q airflow/dags ingestion spark ml postgres streamlit control_api monitoring testing/unit`: PASS.
- `ruff check airflow ingestion spark ml postgres streamlit control_api monitoring testing`: PASS after safely removing two unused imports (`HTTPError`, `URLError`) from `streamlit/pages/03_Platform_Operations.py`.
- Unit tests excluding `testing/unit/spark_jobs`: **168 passed, 4 warnings, 3 subtests passed** in 12.26s.
- `scripts/verify_dwh_pre_schema_contracts.py`: `PRE_SCHEMA_ARTIFACTS_VALID=YES`, `SCHEMA_FREEZE_GO=NO`. Do not freeze schemas until the listed semantic, licensing, source-provenance and registry blockers are resolved.
- `scripts/verify_dwh_geography.py`: PASS; 27/27 governorate codes/names match the current CAPMAS 2017 reference and all three current OpenAQ locations resolve to one polygon. Boundary vintage/licensing still needs review before production.
- `scripts/verify_dwh_source_schema_compatibility.py`: PASS; 2 physical variants across 173 files, 20,429 rows read, all record IDs non-null/unique, no source Parquet rewritten.
- Spark-specific unit tests: the Windows-host run started a local JVM but stalled on the first Spark action. The test module itself notes that it is intended to run inside the Apache Spark image. Defer this suite to the Spark container once Docker Engine is healthy; do not count it as passed.
- `ruff` was re-run after the import cleanup and all scanned Python paths passed.
