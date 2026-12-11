# Legacy-to-V2 Repository and Local Runtime Cutover

**Status:** tracked code, curated artifacts and research dashboards migrated; local runtime cutover remains a controlled, backup-first operation.  
**Date:** 11 December 2026  
**Canonical repository:** https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform-v2

## 1. Migration result

The latest reviewed legacy changes were merged into V2 through [PR #1](https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform-v2/pull/1), **Migrate latest legacy-platform work into canonical V2 architecture**.

- Legacy source main at migration: `beadefa1ff0a5bd1a3dc293fabc4478d0970e99e`.
- V2 merge commit: `714d0cb0099252a97805fc367eece1caf9236d7b`.
- Follow-up Git LFS text/binary attribute correction: `c2292e4e53ee8590dd7dd82f16c3fe199ca89e67`.
- PR import: 153 changed files, 3,384 additions and 65 deletions. Its migration record reports 116 unique LFS objects (about 138 MB).
- The seasonal CAMS EAC4 dashboard and its 2024–2025 source panel, manifest and CAPMAS geography now live in the numbered V2 layers.
- The five-day PM2.5/PM10 research inference adapter, CatBoost artifacts, scoped training approval, model bundle and held-out fixture now live under `07_Machine_Learning/`.
- The import preserved V2's 12-layer ownership. It did not flatten legacy folders into the repository root.

The V2 local working folder was checked on 11 December: it is at `c2292e4e53ee8590dd7dd82f16c3fe199ca89e67`, has no reported tracked/untracked changes, and its `origin` points to the V2 GitHub repository. The legacy local folder remains separate as a rollback/reference copy.

## 2. Before touching runtime state

Keep the legacy folder and repository intact until V2 has passed the local smoke and source-to-dashboard rehearsal. Do not delete the legacy folder, Git history, Docker volumes, PostgreSQL volumes, Kafka checkpoints or Delta data as part of a code migration.

Record the current state before cutover:

```powershell
$Legacy = 'D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform'
$V2 = 'D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform-v2'

git -C $Legacy status --short
git -C $Legacy rev-parse HEAD
git -C $V2 status --short
git -C $V2 rev-parse HEAD
git -C $V2 remote -v
docker compose -f "$Legacy\docker-compose.yml" ps -a
docker volume ls
```

Back up the old PostgreSQL OLTP database and record the Docker volumes that contain durable data. Keep the backup outside both Git working trees. Do not use `docker compose down -v`, `docker volume prune`, or a fresh-install SQL script against a populated database.

## 3. Verify the V2 checkout and Git LFS artifacts

The V2 local checkout is already synchronized to the current main revision. After future pulls, or on a fresh workstation, run:

```powershell
Set-Location 'D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform-v2'
git status --short
git fetch origin
git switch main
git pull --ff-only origin main
git lfs install
git lfs pull
git lfs fsck
```

Confirm these curated files exist as real files, not short Git LFS pointer stubs:

- `06_Lakehouse_Storage/Analytics_Data/cams_eac4_map_research_2024_2025.csv`
- `06_Lakehouse_Storage/Analytics_Data/cams_eac4_map_research_2024_2025_manifest.json`
- `06_Lakehouse_Storage/Analytics_Data/capmas_governorates_2017_validated.geojson`
- `07_Machine_Learning/Models/research/eaqi_five_day_emulation/b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2/model_bundle.json`
- The PM2.5 and PM10 `.joblib` model files under the same model directory.

The repository CI materializes the actual five-day model bundle and reruns its 780-row historical held-out smoke fixture. Curated analytics data and model artifacts are versioned; generated runtime data is not.

## 4. Rebuild local configuration carefully

Create the V2 `.env` from `.env.example` only when it does not already exist. Port the required values from the legacy `.env` one variable at a time after reviewing the V2 `.env.example`; do not overwrite the old file or blindly copy it wholesale. The V2 layout has renamed packages, changed file paths and clarified database ownership.

Recreate the additional ignored environment files referenced by `docker-compose.yml` from their documented V2 inputs. Keep API tokens, OpenAQ keys, Kafka SASL/TLS material, Airflow Fernet/JWT keys, PostgreSQL passwords, Telegram tokens and Azure credentials out of Git. The presence of an old `.env` does not prove that all its values are still valid for V2.

For Kafka, inspect the existing certificate/truststore pair and its password before reusing it. If its provenance or validity is uncertain, provision a replacement rather than copying it blindly.

## 5. Preserve data and service identity

| State | Cutover rule |
|---|---|
| PostgreSQL OLTP | Back up first. Restore only into the intended V2 OLTP database, then apply forward migrations with the canonical migration runner. Never replay the fresh-install schema against populated data. |
| Airflow metadata | Treat separately from OLTP. Preserve or intentionally reinitialize it according to the deployment plan; do not merge it into the operations database. |
| Kafka | Preserve broker identity, topics, consumer groups and required TLS/SASL configuration. Do not reset offsets or checkpoints as a repository migration shortcut. |
| Bronze/Silver/Gold and Delta | Keep the existing ADLS/Delta locations and Unity Catalog identities stable. Local path changes do not authorize moving or deleting cloud data. |
| Streaming checkpoints | Preserve exact checkpoint paths and ownership. Do not reuse a checkpoint for a changed query without a reviewed compatibility decision. |
| Databricks Workspace and Jobs | Reconcile Workspace notebook paths and Job source references with the V2 deployment. A GitHub folder move does not update Workspace files or deployed Jobs automatically. Keep existing Job IDs unless a reviewed deployment requires a change. |
| Azure resources | No Azure resources are deployed or changed by this Git migration. Resolve the existing regional Databricks quota/default-compute-size warning before starting paid compute or deploying resources. |

The legacy repository's `data/` folder is not the V2 data architecture. Transfer only reviewed runtime state to its canonical V2 destination after recording provenance, ownership, retention and checkpoint semantics. Do not bulk-copy ignored scratch data into Git.

## 6. V2 local validation and startup order

From the V2 root:

```powershell
docker compose config --quiet
docker compose build
```

Before starting services, confirm the legacy stack is not still using the same Compose project/container names and that the backups above are complete. Stop the old services without deleting their volumes. Then start V2:

```powershell
docker compose up -d
docker compose ps -a
```

Do not remove volumes to resolve startup conflicts. Review service health and logs, then verify the Streamlit health endpoint, Control API health, PostgreSQL OLTP migrations, Kafka connectivity, Airflow scheduler/DAG state and the intended Databricks pipeline path.

The CI run validates the Compose model, builds every active application/devtools image, tests Streamlit HTTP health, bootstraps an isolated PostgreSQL 16 database, and runs isolated Spark tests. It does **not** start the complete application stack or rehearse the live Azure/Databricks source-to-dashboard path.

## 7. Go/no-go boundary

The repository/code migration is complete and validated. The remaining work is local operational cutover: reviewed secrets/configuration, backup and selective restore of persistent state, service startup and a source-to-dashboard rehearsal.

The five-day PM2.5/PM10 model remains a research emulator against CAMS EAC4 modeled reanalysis. Historical NOAA GFS publication/availability times are not point-in-time qualified, and it is not approved for operational Forecast Gold, AQI conversion, health alerts or scheduled live inference. Do not promote it as a live forecast during cutover.
