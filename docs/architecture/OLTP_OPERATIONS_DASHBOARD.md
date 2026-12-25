# EAQI Operational OLTP and Operations Dashboard

**Implementation snapshot:** 11 December 2026  
**Runtime database:** `egypt_air_operations`  
**Database service:** `postgres` (PostgreSQL 16)  
**Application role:** `operations_app`  
**Operations UI:** `http://localhost:18502`

## 1. Responsibility boundary

The OLTP database stores mutable operational state only. It is not the Analytics DWH and is not the ML training store.

| Data domain | System of record |
|---|---|
| Service registry and runtime telemetry | PostgreSQL OLTP |
| Operational anomaly alert records | PostgreSQL OLTP |
| Notification events, preferences, deliveries and attempts | PostgreSQL OLTP |
| Infrastructure control-action audit records | PostgreSQL OLTP |
| Airflow DAG metadata and task state | Separate Airflow metadata PostgreSQL + Airflow API |
| Monthly Analytics and AQI Gold products | Databricks Delta Lake on ADLS Gen2 |
| ML training data and model artifacts | Separate Parquet research dataset and model bundle |

The database has no foreign keys into Delta Lake. Where operational records refer to sources, governorates or metrics, they retain natural descriptive codes instead of depending on warehouse surrogate keys.

## 2. Active relational model

Canonical bootstrap: `12_Infrastructure_DevOps/PostgreSQL/oltp/schema.sql`.

| Table | Responsibility |
|---|---|
| `service_registry` | Expected long-running Compose services, category and monitoring enablement |
| `service_status_events` | Append-oriented service state, health, restarts, CPU, memory and Docker details |
| `control_action_audit` | Operational control requests and outcomes |
| `anomaly_alerts` | Pollutant anomaly records with suppression reason and delivery metadata |
| `notification_recipients` | Telegram recipients |
| `notification_preferences` | Per-recipient category, minimum severity and cooldown |
| `notification_events` | Deduplicated operational notification lifecycle |
| `notification_deliveries` | One delivery state per event and recipient |
| `notification_delivery_attempts` | Append-only outcome history for each delivery |
| `platform_migrations` | Applied OLTP migration versions |

The live database contains 10 public tables: the nine application tables above plus the migration ledger. The 11 December 2026 implementation closeout verified six FK relationships: service_status_events.service_key → service_registry.service_key; nullable control_action_audit.service_key → service_registry.service_key; notification_preferences.recipient_id → notification_recipients.recipient_id; notification_deliveries.notification_id → notification_events.notification_id; notification_deliveries.recipient_id → notification_recipients.recipient_id; and notification_delivery_attempts.delivery_id → notification_deliveries.delivery_id. The current schema has explicit primary keys, foreign keys, unique constraints, finite ranges/checks where applicable, and indexes for recent/history lookups. The runtime registry snapshot at that closeout had 15 enabled services and 9 disabled optional/retired historical entries.

ERD assets: [OLTP schema PNG](erd/OLTP_OPERATIONS_ERD.png) · [Editable draw.io source](erd/OLTP_OPERATIONS_ERD.drawio).

## 3. Runtime ingestion of operational telemetry

The `platform-collector` service reads Docker container inventory through the restricted `docker-socket-proxy` endpoint. It does not receive unrestricted Docker control access.

Each collection cycle:

1. Reads the enabled long-running service registry.
2. Matches Docker Compose project/service labels to the expected service codes.
3. Reads container state, health, restart count and resource statistics when available.
4. Writes a new `service_status_events` sample.
5. Emits a deduplicated notification event when a running service stops, becomes unhealthy, or recovers.
6. Prunes samples older than the configured retention window (default 30 days).

Services without Docker healthchecks are represented as running without a healthcheck, not as failed. A service absent from Docker inventory is explicitly recorded as `missing`, so disappearance does not leave an indefinitely green last-known state.

The collector only monitors rows with `service_registry.is_enabled = true`. Optional-profile and retired services remain in the registry as disabled audit records.

## 4. Notification lifecycle

The notification worker owns delivery execution:

1. Registers the configured Telegram recipient and default category preferences.
2. Selects open notification events that meet enabled category/severity preferences.
3. Applies deduplication and per-category cooldown rules.
4. Creates a delivery row for each recipient/event pair.
5. Sends through Telegram only when worker credentials are configured.
6. Records each success or failure in `notification_deliveries` and `notification_delivery_attempts`.
7. Retries eligible failures with bounded exponential backoff and a maximum attempt count.

The Streamlit dashboard can update notification preferences, resolve open events, suppress historical anomaly records with a reason, inspect delivery states, and inspect delivery attempts. Queueing a test event is an explicit user action and is labelled as potentially sending an external Telegram message.

## 5. Operations dashboard

The separate `streamlit-operations` container serves port 18502 and uses only OLTP credentials/network access plus the Airflow read-only API client.

| Dashboard tab | Capabilities |
|---|---|
| Overview | Service counts, healthy/unhealthy/stale telemetry, open notifications, pending/failed deliveries, database state |
| Services | Search/filter service inventory, enabled/disabled state, last sample, restarts, CPU/memory history |
| Anomaly records | Historical anomaly list, severity filters and reasoned suppression |
| Notifications | Event lifecycle, delivery queue, attempt outcomes, recipient preferences and explicit test-event queueing |
| Airflow | DAG pause state and latest run status through the Airflow API; no DAG trigger or task mutation |
| Database & audit | PostgreSQL version/size, applied migrations, approximate table row counts/sizes, control-action history |

The dashboard intentionally does not expose Docker start/stop/restart controls. Infrastructure control remains a separate allowlisted API and is not silently coupled to the notification/operations UI.

## 6. Migrations and deployment

Active migrations are stored under `12_Infrastructure_DevOps/PostgreSQL/migrations/` and are applied by the one-shot `postgres-migrations` service. The runner refuses to execute unless the target database is exactly `egypt_air_operations`.

Migration `20261211_005_reconcile_oltp_registry_and_dashboard_indexes`:

- Adds indexes for global service history/retention, open notifications, due delivery retries, unsuppressed alerts and per-service control-action history.
- Registers the three default runtime services previously missing from the seed: Airflow metadata PostgreSQL, Docker socket proxy and Streamlit Operations.
- Disables retired IoT/legacy records and opt-in profile services in the default runtime registry.
- Does not drop tables or delete historical event/status rows.

Operations image: `12_Infrastructure_DevOps/Docker/streamlit-operations.Dockerfile`. It includes the OLTP read-model repository and mounts the dashboard page as read-only source.

## 7. Security and isolation

- PostgreSQL has no published host port and is attached only to the internal `postgres-private` network.
- `operations_app` is a non-superuser role without CREATEDB or CREATEROLE.
- The operations UI has no Docker socket/API access.
- The platform collector receives Docker API read access through a restricted socket proxy; Docker mutation endpoints are disabled.
- The notification worker receives Telegram credentials only from ignored environment files.
- The operations dashboard masks recipient references and never displays tokens or passwords.
- Airflow is queried through its authenticated API; the dashboard does not connect to the Airflow metadata database.
- Analytics Streamlit and Operations Streamlit remain separate containers with separate data access.

## 8. Backup and recovery

Before the 11 December 2026 OLTP hardening pass, a custom-format PostgreSQL backup was created and successfully inspected with `pg_restore -l`:

`backups/oltp_completion_20261211/egypt_air_operations_before.dump`

Routine backup/restore remains an explicit operator procedure; no always-on backup DAG or cross-database backup worker is deployed. Do not use `docker compose down -v` as a backup or cleanup procedure.

## 9. Operational limits

- The hourly pollutant anomaly detector is parked; the dashboard labels stored anomaly records as historical and does not imply new scoring is running.
- A Telegram test event can cause an external message only after a user explicitly confirms the action and worker credentials/recipient are configured.
- Docker healthcheck-less services can be shown running without a healthcheck; that is distinct from healthy.
- Service history is retained for a bounded number of days, not indefinitely.
- Airflow task logs and DAG control actions remain in the Airflow UI, not in the OLTP dashboard.
