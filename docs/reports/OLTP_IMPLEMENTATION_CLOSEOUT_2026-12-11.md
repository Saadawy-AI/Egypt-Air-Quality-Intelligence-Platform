# EAQI OLTP Implementation — Execution Plan and Closeout

**Date:** 11 December 2026 (Africa/Cairo)  
**Scope:** Active PostgreSQL operational database through the Streamlit Operations Dashboard  
**Implementation target:** Local Docker Compose only; no Azure/Databricks compute, no Git commit/push, and no unsolicited external Telegram messages.

## 1. Final status

**Core OLTP + Operations Dashboard: implemented and locally verified.**

The project already had a working OLTP database and a first-generation Operations page. This work completed and connected the missing operational pieces rather than creating a second database or resurrecting the retired PostgreSQL OLAP design.

- PostgreSQL OLTP: existing data preserved; one additive migration applied.
- Operational schema: 10 public tables and 6 live foreign-key relationships.
- Registry: 15 enabled long-running services and 9 disabled optional/retired historical entries.
- Telemetry collector: now records every enabled registry service each cycle; absent containers become an explicit `missing` state.
- Operations read-model repository: separated into `monitoring/oltp_repository.py`.
- Streamlit Operations: expanded into six operational tabs.
- Docker image: rebuilt and operations container recreated.
- Collector: recreated to load the updated collector logic.
- Dashboard health endpoint: HTTP 200 at the final validation.
- Streamlit AppTest: 0 exceptions, 19 metrics, 12 dataframes, 6 tabs, 5 buttons; database rendered without query errors.
- Full repository unit suite: 691 passed, 13 skipped, one non-blocking Joblib core-detection warning.

## 2. Execution plan and results

| Phase | Work | Result |
|---|---|---|
| 1 | Inspect active schema, live DB, role grants, relationships, registry, services, workers and dashboard | Completed |
| 2 | Capture a pre-change backup and verify its archive | Completed |
| 3 | Reconcile service inventory and add workload indexes using an additive migration | Completed |
| 4 | Extract parameterized OLTP read/write models and correct nullable SQL filter typing | Completed |
| 5 | Upgrade service collection for missing-container detection and disabled-service awareness | Completed |
| 6 | Rebuild Operations Streamlit image and expand dashboard workflows | Completed |
| 7 | Recreate collector, run UI/AppTest, health, database and full unit validation | Completed |
| 8 | Capture and verify a post-change backup; update architecture documentation | Completed |

## 3. Database and schema findings

Live database: `egypt_air_operations`  
PostgreSQL service: `postgres`  
Application role: `operations_app`

The role was verified as a non-superuser with `rolcreatedb=false` and `rolcreaterole=false`. PostgreSQL has no published host port and remains on the private Compose network. Airflow metadata is stored by its separate `airflow-meta-postgres` service.

The active database has these 10 public tables:

1. `service_registry`
2. `service_status_events`
3. `control_action_audit`
4. `anomaly_alerts`
5. `notification_recipients`
6. `notification_preferences`
7. `notification_events`
8. `notification_deliveries`
9. `notification_delivery_attempts`
10. `platform_migrations`

Six live foreign-key relationships were verified:

- `service_status_events.service_key → service_registry.service_key`
- `control_action_audit.service_key → service_registry.service_key`
- `notification_preferences.recipient_id → notification_recipients.recipient_id`
- `notification_deliveries.notification_id → notification_events.notification_id`
- `notification_deliveries.recipient_id → notification_recipients.recipient_id`
- `notification_delivery_attempts.delivery_id → notification_deliveries.delivery_id`

The database contains operational state only. It does not contain Analytics dimensions/facts, ML features, model artifacts, forecasts or ranking tables.

## 4. Migration 005 — registry and index reconciliation

Applied successfully:

`postgres/migrations/20261211_005_reconcile_oltp_registry_and_dashboard_indexes.sql`

Migration version recorded in `platform_migrations`:

`20261211_005_reconcile_oltp_registry_and_dashboard_indexes`

The migration:

- Adds `ix_service_status_events_observed_at`.
- Adds `ix_notification_events_open_recent`.
- Adds `ix_notification_deliveries_due`.
- Adds `ix_anomaly_alerts_unsuppressed_recent`.
- Adds `ix_control_action_audit_service_recent`.
- Registers missing default Compose services: Airflow metadata PostgreSQL, Docker socket proxy and Streamlit Operations.
- Disables optional-profile services and retired service records in the active inventory.
- Does not drop tables, truncate tables, or delete historical status/event/notification data.

Post-migration registry: 15 enabled services and 9 disabled optional/retired records. The live 15 enabled records all had fresh Docker samples at the final inspection: 15 running, 10 with a Docker healthcheck reporting healthy, and 5 running with Docker health status `unknown` (no healthcheck), not falsely classified as failed.

## 5. Collector and event lifecycle

Updated file: `monitoring/notifications/platform_collector.py`

The collector now uses the enabled service registry as the expected inventory. Each polling cycle records a sample for every enabled service. If an enabled service is absent from Docker inventory, it records `state='missing'` and `health_status='unhealthy'` with explanatory details. Disabled and retired registry entries are not sampled.

A Docker healthcheck-less container with state `running` is shown as `running · no healthcheck`; it is not treated as unhealthy merely because Docker has no healthcheck configured.

Service transition notification generation remains deduplicated. The collector receives Docker API access through the existing restricted socket proxy; no Docker control permissions were added.

Notification lifecycle remains in the central worker:
- recipient registration and category preferences;
- event filtering and cooldown;
- delivery queueing and Telegram dispatch when credentials are configured;
- bounded retries and per-attempt history.

No Telegram test event was queued by this implementation run, and no external test message was sent.

## 6. Operations dashboard

Application: `streamlit/pages/03_Platform_Operations.py`  
Read models: `monitoring/oltp_repository.py`  
Docker image: `infra/docker/streamlit-operations.Dockerfile`  
Local URL: **http://localhost:18502**

The dashboard now contains six tabs:

| Tab | Functionality |
|---|---|
| Overview | Service counts, freshness, healthy/unhealthy state, open notifications, failed/pending deliveries, anomaly records, database summary |
| Services | Search, category filtering, disabled-service inclusion, latest state, restarts, CPU/memory, 24-hour telemetry history |
| Anomaly records | Historical anomaly records, severity filtering, suppression with mandatory reason |
| Notifications | Event filtering/search, resolve action, delivery queue, attempts, recipient preference management, explicitly confirmed test-event queue |
| Airflow | Read-only DAG pause state and latest DAG run through authenticated Airflow API |
| Database & audit | PostgreSQL version/size, migrations, table estimates/sizes, control-action audit |

The Operations application has OLTP credentials and the operations network only. It does not connect to Analytics Delta/Unity Catalog. It reads Airflow state through the authenticated API rather than using Airflow metadata credentials. Docker start/stop/restart controls are intentionally not part of this dashboard.

The image includes the new `monitoring/oltp_repository.py` module, and the dashboard container was rebuilt and recreated.

## 7. Backups

Two custom-format backups exist:

- Before changes: `backups/oltp_completion_20261211/egypt_air_operations_before.dump` — 769,876 bytes.
- After changes: `backups/oltp_completion_20261211/egypt_air_operations_after.dump` — 774,953 bytes.

Both archives were successfully inspected with `pg_restore -l`. A restore drill into a separate temporary database was not performed, to avoid adding an unnecessary database to the active Compose environment.

## 8. Validation evidence

- Python compile checks: passed for repository, collector and Operations page.
- Ruff: passed for changed Python sources and tests.
- Docker Compose configuration validation: passed.
- Focused OLTP/dashboard/collector/database-separation/backup tests: 21 passed.
- Full repository unit suite: **691 passed, 13 skipped, 1 warning** in 30.37 seconds.
- Skipped tests were existing Spark container integration or isolated PostgreSQL DSN tests; they were not silently counted as passing.
- Streamlit AppTest inside the rebuilt Operations container: **0 exceptions**, 19 metrics, 12 dataframes, 6 tabs, 5 buttons.
- HTTP health endpoint: `http://localhost:18502/_stcore/health` returned **200**.
- PostgreSQL remained healthy; Airflow API server was healthy after Compose recreated the image dependency; platform collector was running with the updated code.
- Live service inventory had 15 enabled service records and current telemetry for each at the final inspection.
- Migration 005 appears in the live migration ledger.

The only test-suite warning was Joblib's Windows physical-core detection falling back to logical cores; the suite completed successfully.

## 9. Current limits and next hardening work

The core OLTP workflow and dashboard are delivered, but a few production-grade extensions remain separate work:

1. Split the shared `operations_app` database owner/runtime identity into narrowly scoped collector, notification-worker and dashboard roles after validating the exact GRANT matrix. The current role is non-superuser, but it owns the operations database and should not be described as table-level least privilege.
2. Add a scheduled, encrypted, off-host backup and a documented restore drill. The current work created and verified local custom-format backup artifacts, but did not deploy a backup schedule.
3. Add retention/archival policy for notification and delivery tables; the collector currently prunes service telemetry only.
4. Define operator roles and authentication for Streamlit Operations if the application will be exposed beyond the local workstation.
5. The hourly pollutant anomaly detector is currently parked; the page explicitly labels anomaly records as historical. No new pollutant anomaly scoring is claimed.
6. Airflow DAG/task logs and manual DAG actions remain in the Airflow UI. The Operations dashboard is read-only for DAG state.
7. Telegram sends remain external side effects; a test event requires explicit confirmation in the dashboard.

No Git commit/push was performed. Azure/Databricks compute and resources were not changed.
