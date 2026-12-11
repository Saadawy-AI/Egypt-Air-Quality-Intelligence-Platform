# EAQI Platform Audit and Remediation — 2026-12-10

**Audit window:** Databricks catalog lifetime 2026-12-08T13:03Z → 2026-12-09T23:33Z; GitHub 2026-11-13 → `3383a07` (audit) / `5944e30` (remediation base).
**Audit mode:** read-only (Unity Catalog `information_schema`, Delta history, GitHub). System tables `system.lakeflow`, `system.compute`, `system.billing`, `system.query` were not accessible; Azure was not accessible.
**Remediation mode:** code changes on branch `fix/audit-remediation-2026-12-10`, delivered as a Pull Request. Nothing was deployed, no Databricks/Azure resource was changed, no checkpoint/offset was touched, and no approval was created or modified.

## 1. Verified findings (evidence summary)

| ID | Sev | Finding | Evidence |
|---|---|---|---|
| EAQI-001 | P1 | EAC4 research dataset not in Unity Catalog: `silver_cams_eac4_governorate_pm25` holds 6,696 rows, 2024-01-01 → 2024-01-31T21:00Z, PM2.5 only (no PM10). Claimed 2024–2025 / 59,157 periods / snapshot `8579b25d…a7a` not found anywhere accessible. | UC query; table property `data_period=2024-01` |
| EAQI-002 | P1 | `ml/training/training_gate.py`, `train_eac4_reanalysis_research.py`, `training_release_approval*.json` absent from GitHub. | `ml/training` listing; code search |
| EAQI-003 | P1 | 2026-12-09: no AQI Gold write 03:00–09:59Z and 13:00–14:59Z (9 hours); two separate job runs wrote in the 15:00Z hour. | `DESCRIBE HISTORY eaqi_fact_governorate_aqi_hourly` |
| EAQI-004 | P1 | `ml_train_pm25.json` non-functional (local path, OLAP, DBFS, single model). | Job JSON + `train_pm25.py` |
| EAQI-005 | P1 | ML DAG scheduled weekly with no approval check. | `eaqi_databricks_ml.py` |
| EAQI-006 | P1 | DWH `SCHEMA_FREEZE_GO=NO`; Gate 0A approvals unchecked. | Validator + decision register |
| EAQI-007 | P1 | Provider metadata not bound to responses (100% of rows); latest-retrieval-wins overwrite keeps no vintage history. | Gold fact profile |
| EAQI-008 | P1 | All Gold writes run as a personal user, not a service principal. | Delta history `userName` |
| EAQI-009 | P1 | Azure private networking / production readiness unverified. | Repo design docs; no Azure access |
| EAQI-010 | P1 | CAPMAS 2017 boundary redistribution rights unresolved. | Decision register |
| EAQI-011 | P2 | UC metadata drift: AQI fact 39 catalog columns vs 44 Delta columns; forecast view 40 vs 45. Root cause: `CREATE TABLE IF NOT EXISTS` after path-based `overwriteSchema` writes. | `information_schema.columns` vs data |
| EAQI-012 | P2 | `eaqi_dim_governorate.governorate_key` is INT in UC but STRING in Delta; monthly fact/ranking are INT. | `typeof()` |
| EAQI-014 | P2 | Attempt-scoped idempotency token makes every Airflow retry submit a new Databricks run. | DAG code + duplicate hour |
| EAQI-015 | P2 | `eaqi_vw_governorate_aqi_forecast_48h` held only 24 hours; root cause is the 2-day Open-Meteo request (see EAQI-016), not the Gold window. | View profile + publisher code |
| EAQI-016 | P2 | `.env.example` duplicated keys; `OPEN_METEO_WEATHER_FORECAST_DAYS` unused. | `.env.example`, `settings.py` |
| EAQI-017 | P2 | Producer uses an Event Hubs SAS key, contrary to the stated no-shared-key posture. | DAG code |
| EAQI-020 | P2 | Bronze/Silver job JSON carried their own (paused) schedules competing with Airflow. | Job JSON |
| EAQI-031 | P3 | Airflow stopped waiting without cancelling the Databricks run; Bronze/Silver task timeout 0. | `databricks_jobs.py`, job JSON |

The full register (38 findings) and coverage matrix are in the audit canvas delivered on 2026-12-09.

## 2. Changes in this Pull Request

| File | Change | Finding |
|---|---|---|
| `airflow/dags/databricks_jobs.py` | `wait_for_run`, `find_reusable_run`, best-effort `cancel_run` on poll timeout | EAQI-014, EAQI-031 |
| `airflow/dags/eaqi_databricks_data_pipeline.py` | `_submit_or_reuse`: on retry, await a successful/active run from the same DAG run instead of re-submitting; schedule and task graph unchanged | EAQI-003, EAQI-014 |
| `airflow/dags/eaqi_databricks_ml.py` | `schedule=None`; preflight task `verify_training_preconditions` before submission, re-checked at submit time | EAQI-005 |
| `airflow/dags/ml_training_preconditions.py` | Fail-closed presence checks (enable flag, numeric job ID, gate file, approval JSON). Never grants approval; `training_gate.py` stays authoritative | EAQI-005 |
| `scripts/publish_governorate_aqi_gold.py` | `MSCK REPAIR TABLE … SYNC METADATA` after registration, result in manifest; `governorate_key` pinned to STRING | EAQI-011, EAQI-012 |
| `scripts/publish_governorate_monthly_gold.py` | `dim_governorate.governorate_key` cast to INT with null guard; metadata sync | EAQI-011, EAQI-012 |
| `infra/databricks/jobs/bronze_serverless_incremental.json`, `silver_serverless_incremental.json` | Removed Databricks schedules (Airflow is sole trigger); task timeout 0 → 3600 s | EAQI-020, EAQI-031 |
| `infra/databricks/jobs/ml_train_pm25.json` | Marked DEPRECATED / deploy forbidden | EAQI-004 |
| `.env.example` | One definition per key; unused weather key removed; owner's `OPEN_METEO_FORECAST_DAYS=3` kept and documented; `EAQI_ML_TRAINING_ENABLED=false`; SAS caveat | EAQI-015, EAQI-016, EAQI-017 |
| `testing/unit/airflow/test_audit_remediation.py` | Tests for run reuse, cancel-on-timeout, fail-closed preconditions, manual ML DAG | — |

Existing contract tests were preserved: hourly schedule `25 * * * *`, five task IDs, `CREATE TABLE IF NOT EXISTS`, `INTERVAL 24/48 HOURS`, `runs/get-output`, atomic snapshot replace, no `pyspark`/`OLAP_PG` in DAG sources.

## 3. Required deployment steps after merge (owner)

1. Rebuild/restart the Airflow image (DAGs are baked into the image).
2. Sync `scripts/publish_governorate_aqi_gold.py` → `/Shared/eaqi/notebooks/governorate_aqi_gold_v1` and `scripts/publish_governorate_monthly_gold.py` → the monthly notebook; verify SHA-256.
3. Run the monthly analytics job once, then confirm `typeof(governorate_key)` = `int` in `eaqi_dim_governorate` and the manifest shows `metadata_sync` = `synced`.
4. Apply the Bronze/Silver job JSON to the live jobs (remove their schedules) or confirm they are already unscheduled.
5. Confirm the live ML DAG appears with no schedule and `EAQI_ML_TRAINING_ENABLED` is unset/false.

## 4. Not remediated by code (owner / approver / admin)

- EAQI-001/002: commit the EAC4 2024–2025 PM2.5+PM10 Silver + manifest and the gate/research files; the approver alone signs `training_release_approval.json`.
- EAQI-006/010: Gate 0A sign-offs, CAPMAS licensing, OpenAQ label-conflict policy.
- EAQI-007: append-only forecast-vintage history product (design approval needed).
- EAQI-008: migrate jobs to a service principal (Entra admin).
- EAQI-009/017: Azure network/RBAC/quota audit; replace SAS with workload identity.
- EAQI-023: enable branch protection on `main` with required `CI` checks.
- EAQI-026: grant system-table access (`system.lakeflow`, `system.compute`, `system.billing`, `system.query`) to investigate EAQI-003 root cause.

Checkpoints and offsets were not changed. Resetting them risks both data loss and duplicate processing and requires a documented replay plan.

## 5. Training readiness after this PR

EAC4 research-only training remains **BLOCKED** (approval artifacts absent; dataset unverifiable). This PR only makes accidental training impossible; it does not authorize training. Operational forecasting remains **NOT OPERATIONALLY QUALIFIED**.
