# Airflow Process-Level OLTP / OLAP Isolation Design
Date: 2026-12-05

> Historical design proposal superseded by the approved 2026-12-07 target architecture. The current target is local Airflow with LocalExecutor, no Celery/Redis workers, and no direct OLTP/OLAP credentials. See docs/operations/AIRFLOW_ORCHESTRATION_2026-11-25.md.

Status: Historical design document; production Celery cutover applied on 2026-12-06, with runtime acceptance still pending

## Objective

The general Airflow control plane must not receive OLAP application credentials or join the OLAP private network. Tasks that need warehouse access must execute in a dedicated worker process with a deliberately narrow network and credential set.

The current LocalExecutor cannot provide this boundary: task callables execute inside scheduler-owned processes, so putting OLAP credentials on the shared Airflow environment exposes them to the scheduler, DAG processor, API server and unrelated operational tasks.

## Selected target topology

Use Airflow's CeleryExecutor with explicit task queues and a dedicated Airflow metadata PostgreSQL service.

| Component | Networks | Database credentials | Queue / purpose |
|---|---|---|---|
| Airflow API server | Airflow metadata private + Airflow execution-control | metadata DB only | UI/API and task execution API |
| Airflow scheduler | Airflow metadata private + broker private | metadata DB only | dispatch |
| Airflow DAG processor | Airflow metadata private only | metadata DB only | parse DAGs; no business DB access |
| Airflow triggerer | Airflow metadata private only | metadata DB only | deferred task coordination |
| Operations Celery worker | Airflow metadata + broker + Airflow execution-control + default + OLTP private | metadata DB + OLTP app only | operations |
| OLAP Celery worker | Airflow metadata + broker + Airflow execution-control + OLAP private | metadata DB + OLAP app only | olap |
| Backup Celery worker | Airflow metadata + broker + Airflow execution-control + OLTP private + OLAP private + control-plane + default | metadata DB + backup-scoped OLTP/OLAP credentials + R2 + control API | backup |
| Redis broker | dedicated internal broker network | broker auth only | Celery transport |

Airflow metadata is control-plane state, not business OLTP data. It must move off the postgres OLTP business server to its own PostgreSQL service, volume, role and internal network before workers are split. Do not store Airflow metadata in egypt_air_operations or egypt_air_warehouse.

## Task routing

- Operational DAG tasks are explicitly routed to the `operations` queue; do not rely on the generic `default` queue.
- egypt_air_quality_ml tasks are explicitly routed to olap.
- egypt_air_quality_backup tasks are explicitly routed to backup.
- No task requiring OLAP credentials may be routed to the operational queue.
- DAG parsing must not establish database connections. The DAG processor receives no OLAP application credentials.
- The ML worker may access Airflow metadata and OLAP only; it must not receive OLTP application credentials.
- Airflow 3 task workers must reach the API server execution endpoint configured by `AIRFLOW__CORE__EXECUTION_API_SERVER_URL`; use a dedicated Airflow execution-control network shared only by the API server and workers. This does not grant access to OLTP/OLAP.
- The backup worker is a controlled recovery bridge and may access both business databases, R2, the Airflow metadata database and the authenticated source-control API solely for its existing coordinated snapshot workflow.

## Credential requirements

1. Use a dedicated least-privilege backup role on each PostgreSQL server. Do not reuse operations_app, warehouse_app, or either server administrator.
2. The backup role must have only the required database CONNECT and object read privileges for pg_dump; verify the exact grants against a disposable PostgreSQL 16 instance before rollout.
3. Put Airflow metadata credentials in a dedicated secret file and service environment, not .env.oltp or .env.olap.
4. Keep OLAP_PGPASSWORD out of API server, scheduler, DAG processor and operational worker environments.
5. Keep PGPASSWORD / OLTP app credentials out of the OLAP worker environment.
6. Keep R2 and source-control credentials only on the backup worker that needs them.

## Deployment sequence (must be staged)

1. Add the dedicated Airflow metadata PostgreSQL service and Redis broker; create isolated volumes and internal networks.
2. Pin the already-available Celery/Redis dependencies in the Airflow image and validate the exact worker startup command against Airflow 3.0.6 in a disposable Compose project.
3. Move Airflow metadata using a verified dump/restore procedure. Do not point two active Airflow deployments at the same metadata database during migration.
4. Add operational, OLAP and backup workers with explicit queue names and isolated env files/networks.
5. Route ML and backup tasks to their dedicated queues; leave operational tasks on the operations queue.
6. Configure an explicit Celery SQL result backend pointing to the dedicated metadata DB (`AIRFLOW__CELERY__RESULT_BACKEND=db+postgresql://...`); do not assume the current `postgresql+psycopg2://` metadata URL will automatically provide the required `db+` backend.
7. Set Redis broker visibility timeout above the longest task timeout (the backup task is 3h30m; use at least 6h), and keep worker concurrency/prefetch at 1 initially.
8. Run import checks and unit tests, then validate each worker's actual environment, Airflow execution-API reachability and business-network isolation from inside its container.
9. Update the backup DAG to dump the new metadata PostgreSQL service through dedicated `AIRFLOW_META_PG*` settings; its current code assumes the metadata DB shares the OLTP host and uses `AIRFLOW_DB_PASSWORD`.
10. Run a manual ML candidate cycle and verify registry writes only in OLAP.
11. Run a backup dry-run against disposable databases and a test R2 bucket/prefix; verify database dumps, model archive, lake archive, Spark stop/resume rollback, object download and SHA-256 checks.
12. Only after all checks pass, remove .env.olap and olap-private from the general Airflow anchor and recreate Airflow services during a maintenance window.
13. Verify operational DAGs, ML schedule, backup schedule, logs, alerts and recovery procedures after deployment.

## Important compatibility and capacity gates

- The live Airflow image is Airflow 3.0.6 with Celery provider 3.12.2, Celery 5.5.2, Redis client 5.3.1 and Redis provider 4.2.0. The CeleryExecutor class imports successfully and `pip check` reports no broken requirements. Provider 3.12.2 declares Airflow >=2.10.0 and Celery >=5.5.0,<6, so the installed versions satisfy its declared dependency floor.
- The installed Celery provider 3.12.2 exposes the CeleryExecutor but its provider metadata has no CLI registration and the `airflow.providers.celery.cli.definition` module is absent. The Celery app registers the Airflow 3 workload handler `execute_workload`; `celery -A airflow.providers.celery.executors.celery_executor.app worker --help` succeeds. The staged overlay therefore uses the direct Celery app entrypoint. A real queued-task execution test is still required before accepting it for production.
- The current Docker Engine reports 8 CPUs and a 5.79 GiB memory ceiling. Existing Spark, Kafka, databases and Airflow components already consume a material share of that ceiling. Keep each worker at concurrency 1 and strict memory limits; measure the aggregate before starting Redis, the new metadata DB and any worker. Do not launch all workers together on the laptop without a capacity gate.
- Preserve the existing weekly ML schedule (Sunday 03:00 UTC) and daily backup schedule (02:00 UTC), retries, timeouts, failure alerts and backup task dependency/trigger rules.
- Keep the existing Airflow metadata database until the migration is verified and rollback artifacts are validated.
- Do not change data-source transports, Spark checkpoint paths, live business schemas or existing database volumes as part of the executor migration.
- Do not remove the old Airflow DAGs until their replacement queues have passed end-to-end tests.

## Current state

The production `x-airflow-common` still injects both `.env.oltp` and `.env.olap`, joins both `postgres-private` and `olap-private`, and uses `LocalExecutor`. The live API server was confirmed to contain `PGHOST`, `PGUSER`, `PGDATABASE`, `OLAP_PGHOST`, `OLAP_PGUSER`, `OLAP_PGDATABASE`, and `OLAP_PGPASSWORD`; its actual Docker networks include both OLTP and OLAP private networks. Production process-level isolation is therefore NOT achieved.

A separate `docker-compose.airflow-celery-staged.yml` overlay has now been created under the opt-in `airflow-celery-staged` profile. Its isolated metadata PostgreSQL, Redis, API server, scheduler, DAG processor and triggerer were created and started. The staged metadata migration and admin-user initialization completed successfully. The staged overlay defines three isolated queue workers and a disposable smoke DAG, but worker containers have not yet been started and no Celery task execution has been proven. The original production Airflow services and both business databases have not been changed.

Runtime probe on 2026-12-05:
- Airflow version: 3.0.6; configured executor: LocalExecutor.
- Celery provider 3.12.2, Celery 5.5.2, Redis client 5.3.1, Redis provider 4.2.0; `pip check` passed.
- `CeleryExecutor` import passed; the provider's registered workload task is `execute_workload`; direct Celery worker CLI help passed. The staged worker definition uses the direct Celery application entrypoint because this installed provider build does not register an `airflow celery` CLI group.
- The production Compose configuration declares `airflow-scheduler`, but no production scheduler container exists. The staged Celery scheduler was started against the new, empty staged metadata database; the production scheduler was not started.
- Docker Engine reports 8 CPUs and 5.79 GiB memory. Existing services and other projects already consume a material share. The staged Redis and metadata PostgreSQL plus staged Airflow control-plane processes are running; no Celery workers have been started yet. Do not start workers until Docker Desktop's backend API is healthy again. Its backend log reports `no route to host` while dialing the Linux Engine endpoint `192.168.65.7:2376`; both WSL distributions still report `Running`. Do not restart Docker Desktop/WSL while the existing Kafka, Spark and database workloads are active without a planned maintenance window.

DAG scope and routing contract:
- `egypt_air_quality_platform`, `egypt_air_quality_monitoring`, and manual `egypt_air_quality_ingestion` route to `operations`. These tasks require OLTP plus Kafka/MQTT/Spark/default-network access and shared project_data as applicable; they do not require OLAP.
- `egypt_air_quality_ml` routes to `olap`; its training task writes candidate artifacts and its registration task writes only to the warehouse.
- `egypt_air_quality_backup` routes to `backup`; it needs OLTP and OLAP backup credentials, the separate Airflow metadata database credentials, R2, project_data/model/backups volumes, and authenticated source-control access to stop/resume Spark.
- Explicitly set the queue on every task (or prove DAG-level defaults propagate) so no task silently falls back to an unintended queue.
- Scheduler and DAG processor need only Airflow metadata access; they do not need OLTP or OLAP business credentials. The operations worker, not the scheduler, owns operational DB access.

No source-transport files were changed during that historical audit.


---

## Superseding update — 2026-12-06

The historical "Current state" above describes the pre-cutover state and is superseded by [the production cutover record](AIRFLOW_CELERY_PRODUCTION_CUTOVER_2026-12-06.md).

Production Compose has now been changed to CeleryExecutor with a dedicated metadata PostgreSQL service, Redis, and three queue-scoped workers. The original metadata database was backed up and restored into the new metadata service; Airflow migration completed successfully. The production services and workers were started.

The final runtime acceptance remains open because Docker Engine stopped responding during post-start verification. In particular, do not mark production isolation as fully accepted until API health/port binding, all worker readiness, queue execution and the final read-only isolation smoke test have been confirmed. The old OLTP-hosted metadata database remains available for rollback.
