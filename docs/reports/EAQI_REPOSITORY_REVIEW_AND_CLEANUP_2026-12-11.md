# EAQI Repository Review, Cloud Audit, and Cleanup

**Review date:** 11 December 2026
**Repository:** `Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform`
**Local branch:** `main`
**Baseline commit:** `4c12b06`
**Review mode:** local source review plus read-only Azure and Databricks inspection

## Executive summary

The repository now has a clearer project entry point and more accurate architecture documentation. The active runtime is an Airflow-orchestrated Azure Event Hubs → Databricks Serverless/PySpark → ADLS Gen2/Delta Lake → validated Streamlit snapshot path. Local Docker Kafka/Spark remains development infrastructure. PostgreSQL is limited to operational OLTP and Airflow metadata.

The live Azure Databricks workspace and Unity Catalog were reachable through the workstation's authenticated Azure CLI identity. The current ARM response reports `isUcEnabled=true`, resolving the older contradictory false observation. Seven Airflow-integrated Databricks Jobs were resolved by ID and name; Bronze and Silver Databricks schedules are configured but paused. The latest listed run for each of the seven was successful at inspection time.

The hourly AQI product had already recovered in the previously scheduled Airflow run: source publishing, Bronze, Silver, AQI Gold and snapshot export all succeeded. The refreshed snapshot had 27 governorates and 48 consecutive future hours in common. No manual Databricks Job, compute, SQL Warehouse, Azure deployment, or paid resource was started during this review.

## 1. Repository structure and content review

Reviewed the root layout, Airflow DAGs and helpers, ingestion adapters, Spark code, ML contracts/evaluation/training/inference/monitoring, Streamlit pages, Azure Bicep, Databricks job definitions, scripts, tests, archives, and project documentation.

### Changes completed

- Rebuilt the root `README.md` as a professional project landing page with a table of contents, end-to-end architecture diagram, cloud/local boundary, product maturity labels, technology stack, repository map, setup commands, test commands, security guardrails, cloud state, and documentation links.
- Updated `docs/PROJECT_MAP.md` with the current runtime boundaries, latest Databricks/ARM verification, paused incremental schedules, AQI pipeline recovery, and outstanding quota/network gates.
- Rewrote `infra/databricks/README.md` to distinguish local Job JSON definitions from the live workspace and to record the seven Airflow-integrated Job IDs, schedule pause states, workspace paths, and operational safety boundaries.
- Updated `infra/azure/README.md` with the current Unity Catalog ARM state and clarified that the reduced-default-compute quota warning is still unresolved.
- Added a top-level archive README for the OpenAQ V2 iteration exports.
- Completed the dated report index: 133 report/evidence files (.md and .json), excluding the index itself.
- Updated the scripts index to include all 232 top-level Python scripts, with explicit execution-safety guidance.
- Strengthened `.gitignore` for local cloud credentials and IaC state, and excluded large reproducible Parquet/CSV research exports under the OpenAQ iteration archive while retaining their JSON manifests.
- Normalized Python formatting and lint across the repository. The formatter changed 424 files and the final format check confirmed 710 files already formatted. Three whitespace-sensitive source-contract tests were made whitespace-robust rather than depending on exact formatting.

### Cleanup decision

No substantive source code, data contracts, research evidence, experiment manifests, model gates, or historical audit iterations were deleted. The large OpenAQ Parquet/CSV outputs remain on the local workstation and are excluded from Git; their manifests and explanatory archive README remain versionable. Historical V1–V9 audit iterations and patch/build scripts are retained because they preserve the reproducibility and provenance of the research work. Temporary Python, pytest, and Ruff caches (41 directories) were removed; operational logs and runtime data were preserved.

## 2. Azure live resource review

Read-only inspection of the currently selected enabled subscription found the EAQI resources in UAE North:

| Resource | Current observation |
|---|---|
| Databricks workspace | `eaqi-databricks-workspace`, Premium SKU, ARM provisioning state `Succeeded`, `isUcEnabled=true` |
| ADLS Gen2 | `egypthairqualitylake`, StorageV2, hierarchical namespace enabled, Standard_LRS, TLS 1.2 |
| Event Hubs | `eaqi-eventhubs-uaenorth-01`, Standard, Active, Kafka enabled |
| Event Hubs topics | `air-quality`, `openaq-measurements`, `weather` |
| Key Vault | Existing Standard vault in the EAQI resource group |

Storage, Event Hubs and Key Vault reported public network access enabled at inspection time. Storage blob public access was disabled. The local Bicep defaults differ from live resources: the template defaults to public networking disabled and Event Hubs Premium, and declares four Event Hubs with 3 partitions/7-day retention; the live namespace uses Standard and has three topics with 4 partitions/1-day retention. The live lake also has a research filesystem not declared in the local Bicep filesystem list.

These are documented configuration differences, not a recommendation to deploy or overwrite live resources. Private endpoints/DNS, Databricks network injection, identity bindings, and other production-hardening work remain incomplete. No Bicep deployment or Azure resource mutation was performed.

## 3. Databricks live workspace review

Authenticated read-only Workspace API calls confirmed:

- Workspace URL: `adb-7405605579692678.18.azuredatabricks.net`.
- Attached metastore: `metastore_azure_uaenorth`.
- Default catalog: `eaqi_databricks_workspace`.
- Visible schemas: `default` and `information_schema`.
- Default schema: 16 tables (15 external Delta tables and one managed Delta table).
- Live EAQI Jobs: 21.

The seven Jobs referenced by the Airflow control plane were resolved by exact ID/name:

| Workload | Job ID |
|---|---:|
| Bronze incremental | `958782656785206` |
| Silver incremental | `68058165618266` |
| AQI Gold publisher | `1002054200749385` |
| AQI snapshot export | `720727514352538` |
| CAMS EAC4 monthly Silver | `246058908267391` |
| Monthly PM2.5 Gold publisher | `823616020007830` |
| Monthly ranking snapshot export | `15471607376558` |

Bronze and Silver have Databricks schedule definitions (5-minute and 10-minute Quartz expressions respectively), but both schedule pause states are `PAUSED`. The hourly Airflow DAG is the current orchestrator. The five publisher/export Jobs are one-time/manual definitions. The latest listed run for each of the seven Jobs was successful during the review. No Job was manually triggered.

The earlier workspace ARM response with `isUcEnabled=false` is superseded by the 11 December ARM response (`true`) and the authenticated Workspace API metastore/catalog read. Unity Catalog is active.

## 4. Runtime and product state

The previous scheduled Airflow run `scheduled__2026-12-10T21:25:00+00:00` completed all five tasks:

1. Source publishing to Event Hubs.
2. Bronze AvailableNow.
3. Silver AvailableNow.
4. AQI Gold publication.
5. AQI snapshot export.

The run completed at 23:44:30 Cairo time. The following scheduled health DAG run passed all nine independent health checks. The refreshed AQI snapshot had 27 governorates, 1,944 series rows, and 48 common consecutive future hours. The recorded source retrieval age was 22.1 minutes against a 180-minute threshold at the 23:45 validation time.

Monthly PM2.5 and CAMS EAC4 snapshots were also reported healthy by the control-plane checks. ML training remains manual/paused and disabled by policy; research artifacts are not an operational forecast.

## 5. Repository security and version-control review

- `.env`, `.env.airflow-jwt`, `.env.airflow-metadata`, and `.env.oltp` are ignored by Git.
- `.env.example` remains the safe configuration template.
- Added ignores for `.databrickscfg`, local Azure CLI state, Terraform state, and common private-key/certificate extensions.
- Scanned 883 tracked/untracked repository paths with local credential-pattern checks. Two pattern matches were non-secret: a secure runtime password-generation implementation and a dummy secret string in a unit-test fixture. No hard-coded cloud credential, access token, private key, SAS key, or live connection string was identified by this scan. This is a local pattern scan, not a substitute for a full Gitleaks/secret-scanner CI run.
- OpenAQ iteration Parquet/CSV files are preserved locally and excluded from Git; JSON manifests remain available for provenance.
- A pre-cleanup backup was created outside the repository:
  `D:\Projects\EAQI_REPO_REVIEW_BACKUP_20261211\`
  - `tracked_changes.patch`
  - `git_status.txt`
  - `untracked_files.zip` (471 untracked files at backup time; 33,321,815 bytes)

The local branch was fetched against `origin/main` before editing; at that point the local and remote branches were aligned (0 ahead / 0 behind). The repository cleanup commit `d760ca2` was pushed successfully to `origin/main` on 11 December 2026. A subsequent GitHub Contents API read confirmed that the new root README is present on the remote branch.

## 6. Validation

| Check | Result |
|---|---|
| Full unit suite | **672 passed, 13 skipped, 1 warning** |
| Ruff lint | Passed |
| Ruff format check | Passed; 710 files already formatted after formatting pass |
| Docker Compose config | Passed |
| Azure Bicep compile | Passed |
| `git diff --check` | Passed after normalizing trailing whitespace in 48 staged text files |
| Azure live resource inspection | Read-only; completed |
| Databricks Workspace API inspection | Read-only; completed |
| Databricks Job execution / compute startup | Not performed |
| Azure deployment / resource mutation | Not performed |

The 13 skipped tests require containerized Spark/Python-worker integration or an isolated PostgreSQL test DSN. The single warning is Joblib's Windows physical-core detection fallback; it does not fail the suite.

## 7. Remaining actions

1. Resolve the Azure Databricks reduced-default-compute warning with an authoritative regional quota/compute startup diagnostic.
2. Decide the desired Azure network and Bicep state before any deployment; do not reconcile drift by blindly deploying the template.
3. Continue monitoring several scheduled hourly AQI cycles for sustained source freshness and snapshot continuity.
4. Keep the five-day operational forecast blocked until independent station labels, full temporal/spatial coverage, point-in-time availability, holdout performance, and signed release approval are complete.
5. Stage only reviewed source/docs/tests and manifests; do not stage local secrets, generated datasets, or ignored research exports.
