# EAQI Databricks Live Workspace Audit

Review date: **2026-12-10**
Timezone: **Africa/Cairo**
Workspace: `adb-7405605579692678.18.azuredatabricks.net`
CLI: **Databricks CLI v1.30.0**

## Scope and access

A fresh authenticated Workspace/Unity Catalog inspection was completed after the CLI was installed and OAuth login succeeded with the `EAQI-READONLY` profile. The audit used read-only inventory, metadata, job-history, Workspace source-export, job-output inspection, and one ADLS manifest download. No job or compute was started.

Important permission distinction: the authenticated identity belongs to the workspace `users` and `admins` groups, but is not an account admin. `metastores current` succeeded and returned the attached workspace metastore; `metastores list` was denied because that account-level operation requires account-admin permission. This is not evidence that Unity Catalog is disabled.

The profile name `EAQI-READONLY` is only a local profile label; it does not enforce read-only permissions. Actual permissions come from the authenticated identity. Keep using it only for read-only commands during this audit.

## Live inventory

| Component | Live observation |
|---|---|
| Jobs | 21 |
| Latest run outcomes | 17 SUCCESS, 3 CANCELED, 1 FAILED |
| Active job runs | 0 |
| Bronze incremental schedule | PAUSED |
| Silver incremental schedule | PAUSED |
| Cluster objects | 7; all TERMINATED |
| SQL warehouse | One Serverless Starter Warehouse; STOPPED, Small, auto-stop 10 minutes, zero active clusters |
| Attached metastore | Present; default catalog is `eaqi_databricks_workspace` |
| Catalogs visible | `system`, `samples`, `eaqi_databricks_workspace` |
| Schemas in EAQI catalog | `default`, `information_schema` |
| Tables in EAQI default schema | 16: 15 external Delta tables and 1 managed Delta table |
| Unity Catalog volumes | 1 managed volume: `cams_staging` |
| External locations | 5: Bronze, Silver, Gold, checkpoints, and workspace-managed storage |
| Storage credentials | 2: `eaqi-adls-managed-identity`, `eaqi_databricks_workspace` |

The Jobs API confirmed the current path contracts:
- Notebook tasks use `/Shared/eaqi/notebooks/...`.
- The Bronze Spark Python task uses `/Workspace/Shared/eaqi/spark/bronze/ingestion.py`.

The workspace notebook directory currently exposes 23 notebooks and a `preflight` subdirectory. These workspace paths are dependencies; do not move or rename them without updating every live job and Airflow reference.

## Job health

The latest run for each of the 21 jobs was inspected. Seventeen latest runs succeeded, three were canceled, and one failed. There are no currently active runs.

The Bronze and Silver incremental jobs remain scheduled as PAUSED. Their latest runs are successful, but that does not mean their recurring schedules are enabled. Do not unpause them without a separate operational decision and cost/quota check.

## Failed AQI Gold publication

The latest run of `eaqi-governorate-aqi-gold-publish-once` failed on **2026-12-10 at 11:53 Africa/Cairo** (run ID `114916884670227`). The 20 most recent runs show 17 consecutive failures from 04:20 through 11:53 after the last success at 03:31 Cairo.

The deployed task `publish_governorate_aqi_gold` raised:

> 48-hour AQI forecast requires 48 hourly instants for each of 27 governorates; found 27 governorates with mismatches: every governorate had 38 hours.

This is a uniform ten-hour shortfall across all 27 governorates, not a single-governorate mapping failure. The notebook's earlier validation gates were passed far enough to reach the forecast coverage assertion; it then failed closed before the Delta output-write section.

Control-flow consequence: the notebook overwrites the Gold manifest with status `publishing` near the beginning of each run and writes the final `published` / `validation_status=passed` manifest only at the end. A direct read-only download from ADLS after the latest failure confirmed the current manifest is exactly 227 bytes and contains `status=publishing`, `validation_status=publishing`, and `started_at_utc=2026-12-10T09:54:06.586165+00:00`. The snapshot exporter checks for `validation_status=passed`, so it should reject the current manifest; no new validated snapshot can be exported until a complete Gold publication succeeds.

The last successful AQI Gold publisher run was at **03:31 Cairo** (run ID `370999644893982`), and the last successful consumer snapshot export was at **03:33 Cairo** (run ID `878932708706894`). The earlier publisher reported `forecast_rows=1,242`, which is exactly 46 × 27. Re-parsing the exported snapshot independently confirmed 24 historical hours and only **46 future hourly instants per governorate**, not 48. The exporter only checked the 27-row current snapshot and that the series was non-empty; it did not independently enforce the 48-hour forecast coverage. Thus, even the last successfully exported snapshot did not meet the advertised 48-hour horizon, and it predates the failed 11:53 publication.

The failing notebook consumes provider-supplied US AQI values from Open-Meteo / CAMS Global. Its source caveat explicitly says these are model-derived estimates, not ground-monitoring-station observations or regulatory-certified measurements. This 48-hour AQI monitoring product is separate from the five-day PM2.5/PM10 ML forecast, whose operational training and deployment gates remain blocked.

## Airflow source-ingestion failure — local runtime

A separate local pipeline failure began after the last successful Bronze/Silver processing at **11:38–11:41 Africa/Cairo**. The Airflow source task `publish_fresh_sources_to_eventhubs` then failed on **11 consecutive hourly DAG runs**, from **12:25 through 22:25 Africa/Cairo** on 10 December. Each failed immediately with:

> ModuleNotFoundError: No module named 'ml'

The error occurs before `run_ingestion` can fetch Open-Meteo/OpenAQ responses or publish records to Event Hubs. Consequently, the subsequent Bronze, Silver, Gold, and snapshot tasks are not reached by those DAG runs. The containers themselves remain Up/healthy; this is a Python dependency/import failure, not an Airflow container-health failure.

The root cause is visible in the repository/runtime contract:
- `infra/docker/airflow.Dockerfile` intentionally copies `ingestion/` and `airflow/dags/`, but not `ml/`, because Airflow is intended to stay a lightweight orchestration/ingestion image.
- `ingestion/common/open_meteo_pipeline.py` imports `ml.evaluation.forecast_vintage_archive.write_snapshot` at module import time.
- That import is unconditional even when the optional archive feature is disabled. In the running Airflow scheduler, `ml` is not importable (`find_spec("ml")` returned none), while `ingestion` is importable. `EAQI_FORECAST_VINTAGE_ARCHIVE_ENABLED` is unset.
- The live scheduler environment has `OPEN_METEO_FORECAST_DAYS=7` (Compose default); the root `.env` does not override this key. The `.env.example` value of 3 is not the value running in the scheduler.

The minimal code-level remedy is to defer importing `write_snapshot` until inside the opt-in archive branch (or a helper called only from that branch), and add a regression test that imports `ingestion.main` without the optional `ml` package when archive mode is off. Do not add the full ML research package and heavy dependencies to the Airflow image merely to satisfy a disabled optional feature.

No source code, image, or running container was changed or rebuilt during this audit. Applying the fix to the live scheduler requires rebuilding and recreating the Airflow image/services; that operational restart was not performed.

## Repository / workspace code reconciliation

The live workspace notebook `/Shared/eaqi/notebooks/governorate_aqi_gold_v1` was exported in SOURCE format and preserved at:

`backups/databricks_workspace_audit_20261210/Shared_eaqi/notebooks/governorate_aqi_gold_v1.py`

Its normalized source lines match the local `scripts/publish_governorate_aqi_gold.py` line-for-line; the files differ by one byte at the byte level only. The live job therefore points to code that is represented in the current local repository, rather than an untracked divergent implementation.

## Reconciliation with Azure ARM

The live Databricks Workspace/Unity Catalog APIs confirm that a metastore is attached and the EAQI catalog is active. This resolves the practical workspace-attachment question in favor of Unity Catalog being available in this workspace. The earlier Azure ARM `isUcEnabled=false` field remains inconsistent with the Databricks API result and should be recorded as an ARM/Workspace metadata discrepancy, not used by itself to conclude that Unity Catalog is disabled.

The account-level metastore listing was not accessible to this workspace identity. Workspace attachment and account-admin inventory are separate permissions.

## Safety and remaining limits

- No job was launched, repaired, canceled, edited, or deleted.
- No cluster or warehouse was started.
- No SQL statement, model training, inference, ingestion, backfill, or Gold publication was run.
- No Azure resource, Unity Catalog object, external location, storage credential, volume, secret, or checkpoint was changed.
- No secret value, token, or credential material was read or displayed.
- The Azure reduced-default-compute/quota warning remains unresolved; this Workspace API audit does not establish regional quota availability.
- No SQL statement or direct current-table Delta profile was run. The prior successful AQI snapshot's stored job output was inspected to verify its historical event-time coverage; the current Silver event-time tail remains unmeasured.

## Next technical gate

1. Diagnose why the future event-time tail did not advance: the 03:33 snapshot had 46 future hours, while the 11:53 failure had 38, an eight-hour reduction across eight hours of wall-clock time. Confirm the effective source-ingestion forecast horizon and Silver's actual event-time tail before changing any quality threshold.
2. Keep the 48-hour publication gate fail-closed. Do not publish a partial 38-hour dataset under a 48-hour product name.
3. Treat the current Gold manifest as invalid (`publishing`) and the last exported snapshot as incomplete (46/48); do not present it as a complete live 48-hour feed.
4. Resolve the compute quota/default-size warning before scheduling further paid runs.
5. Keep the five-day PM2.5/PM10 ML product separate from this provider-derived 48-hour AQI feed.
