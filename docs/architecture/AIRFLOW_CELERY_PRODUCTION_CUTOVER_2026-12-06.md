# Airflow Celery Production Cutover Record
Date: 2026-12-06

> Historical runtime record for 2026-12-06. This documents the previously deployed Celery topology, not the new target design. The approved 2026-12-07 Airflow design uses LocalExecutor for local orchestration only; see docs/operations/AIRFLOW_ORCHESTRATION_2026-11-25.md. Existing running containers may still reflect this historical state until a controlled cutover.

## Status

The production Compose configuration has been migrated from LocalExecutor to CeleryExecutor. The dedicated metadata database was restored and migrated, and the production Airflow services and three queue workers are running. Airflow API access, queue routing and OLTP/OLAP worker isolation passed runtime checks. Silver processing has now completed for the current platform run; Gold completion is still pending. Docker/WSL integration has become intermittently unresponsive again, so final operational stability is not signed off.

## Changes applied

- The production Airflow common configuration now contains only Airflow metadata/control-plane settings; it no longer injects `.env.oltp` or `.env.olap`.
- Added dedicated `airflow-meta-postgres` and `airflow-redis` services, volumes and internal networks.
- API server, scheduler, DAG processor and triggerer have no OLTP/OLAP business credentials or business database networks.
- Added three production Celery workers:
  - `airflow-worker-operations`: OLTP credentials and `postgres-private`; no OLAP credentials/network.
  - `airflow-worker-olap`: OLAP credentials and `olap-private`; no OLTP credentials/network.
  - `airflow-worker-backup`: explicit dual-database recovery bridge, R2 and source-control API access.
- Added a dedicated internal execution-control network and a dedicated bridge API-client network. The API-client network is non-internal so the API Server can publish host port `127.0.0.1:8082`; Streamlit clients share it without joining the metadata network.
- Added `/opt/airflow/dags` to `PYTHONPATH` in the Airflow image and production Compose services so Airflow 3 DAG processors and task workers can import shared DAG helper modules.
- Re-serialized the production DAGs after cutover to refresh queue assignments in Airflow metadata; the serialized DAGs now route platform/monitoring/ingestion to `operations`, ML to `olap`, and backup to `backup`.
- Set the production executor to `CeleryExecutor`; workers use the Airflow 3 Celery workload handler.
- Routed DAGs explicitly: platform, monitoring and ingestion to `operations`; ML to `olap`; backup to `backup`.
- Updated the backup DAG to dump Airflow metadata through `AIRFLOW_META_PG*`, rather than the former OLTP-hosted `airflow` database.

## Metadata migration and rollback artifact

- Final pre-cutover dump: `backups/postgres/airflow_metadata_final_pre_cutover_20261206.dump`.
- Dump size: 822,315 bytes; `pg_restore -l` successfully read its archive catalogue.
- Restored into the new dedicated `airflow_meta` database on `airflow-meta-postgres`.
- Post-restore checks: 57 public tables, 1,125 DAG runs and 1 Airflow user.
- `airflow db migrate` completed successfully against `airflow-meta-postgres`; the existing admin user was retained.
- The original OLTP-hosted Airflow metadata database has been retained for rollback. It has not been dropped.

## Verification completed

- Production `docker compose config -q`: passed.
- Static runtime-topology inspection of rendered Compose config: control-plane services have no business database environment keys; Operations worker has OLTP only; OLAP worker has OLAP only; Backup worker is the only dual-database bridge.
- Staged Compose isolation smoke workflow was extended to perform read-only SQL identity checks against the intended database(s), and to verify cross-database DNS isolation for Operations and OLAP workers.
- Unit contract suite: 19 passed (Airflow isolation and database-separation contracts).
- The staged Celery services and production Airflow services were started. The production OLAP and Backup worker logs showed connections to the production Redis broker and dedicated metadata PostgreSQL and the expected queue names.

## Runtime acceptance gates

The Airflow infrastructure acceptance gates are closed: Docker Engine is responsive; the API host binding and health endpoint work; all three Celery queues execute; the Streamlit clients reach the API; DAG imports are clean; and runtime credentials/networks match the intended isolation. The remaining open gate is the data-plane freshness check documented in the follow-up below. The old OLTP-hosted Airflow metadata database remains retained for rollback.

## Safety boundary

No OLTP or OLAP business schema/data was modified during the cutover. The old Airflow metadata database remains available for rollback. The migration did not modify data-source ingestion services. No Git commit, push, reset or branch operation was performed.


### Post-start observation

A host-side request to `http://127.0.0.1:8082/api/v2/monitor/health` initially failed to connect. Docker Engine later recovered after the user started Docker Desktop again. The API publication issue was traced to the API-client network being marked internal; converting only that dedicated client network to a bridge network allowed the host port binding to work. The historical failure is resolved; see the follow-up record below.

## Follow-up runtime recovery and acceptance — 2026-12-06

### Airflow infrastructure — passed

- Docker Engine is responsive again (Docker Engine version 29.10.1); production containers are running and the staged Celery test containers have been stopped. Their volumes were retained.
- Docker port inspection confirms 8080/tcp is published to 127.0.0.1:8082.
- Host health request to http://127.0.0.1:8082/api/v2/monitor/health returned HTTP 200 with metadata database, scheduler, triggerer and DAG processor all healthy.
- Both Streamlit containers reached http://airflow-api-server:8080/api/v2/monitor/health and received HTTP 200.
- Airflow import check returned No data found; the production DAG bundle contains no import errors.
- Runtime environment/network checks confirmed:
  - API server, scheduler, DAG processor and triggerer have no OLTP or OLAP credentials.
  - Operations worker has OLTP credentials/network only.
  - OLAP worker has OLAP credentials/network only.
  - Backup worker is the only worker with both database scopes and the explicit backup/control egress networks.
- The serialized DAG definitions were inspected after airflow dags reserialize; all task queues are correct: Operations, OLAP and Backup. No active DAG task remained on the unused default queue.
- A temporary read-only production smoke DAG completed successfully on all three queues. Operations verified OLTP identity and denied OLAP DNS; OLAP verified warehouse identity and denied OLTP DNS; Backup verified both database scopes and metadata access. The temporary DAG file and its nine metadata records were removed afterward.
- Targeted regression tests: 19 passed. docker compose config -q passed. git diff --check passed with line-ending warnings only.

### Data-plane pipeline — still being verified

- The scheduled platform run scheduled__2026-12-06T08:15:00+00:00 passed preflight and ingestion.
- Ingestion published 7 OpenAQ records and 2,592 Open-Meteo records, with a reported 100% Kafka delivery rate. The Bronze freshness gate passed.
- wait_for_fresh_silver succeeded at 09:11:18 UTC and fresh Silver batches were written for air_quality (batch 244), openaq_measurements (batch 235) and weather (batch 181). Silver Structured Streaming uses a 10-minute trigger; Gold uses a 1-minute trigger.
- wait_for_fresh_gold_batch started at 09:13:38 UTC and was still running at the last successful metadata query. No new Gold Parquet output was confirmed before Docker/WSL calls became unreliable; the final Gold quality gate remains unverified.
- The 09:00 monitoring DAG run failed its Gold freshness check because the latest committed Gold batch was older than the configured six-hour threshold. This is a data-plane freshness issue, not an Airflow API or queue-isolation failure; it remains open until the current Silver/Gold cycle completes.
- The cutover-day scheduled Backup and ML runs were deliberately skipped/closed to prevent a real Spark-stop/backup operation or model training during migration. Both DAGs were unpaused afterward; their schedules remain enabled.

### Rollback and safety

- The old OLTP-hosted Airflow metadata database and the final pre-cutover dump remain available. Neither was deleted.
- No Git commit, push, reset or branch operation was performed.
- No data-source ingestion services were modified.

### Intermittent Docker/WSL issue — awaiting safe recovery

- After Silver completed, Docker CLI calls became very slow or stalled again. A Docker version request eventually returned 29.10.1 and a later docker ps completed, but some docker exec/inspect calls remained blocked.
- A WSL Ubuntu command failed with Wsl/Service/WSAETIMEDOUT after 30 seconds. The Windows vmmemWSL process was using about 5.9 GB; Windows reported about 3.5 GB available out of 16 GB physical memory.
- The host API health request timed out during this period. Scheduler logs also recorded a temporary DNS resolution failure for airflow-meta-postgres. The metadata PostgreSQL container had previously reported healthy.
- No Docker Desktop, WSL or container restart has been attempted during this recurrence. The Gold freshness task was still running at the last successful metadata query. A restart would interrupt Kafka/Spark streaming and active Airflow work, although persistent checkpoints and metadata are retained; obtain user approval before a disruptive restart.
