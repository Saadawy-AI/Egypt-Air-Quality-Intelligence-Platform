# Azure DWH Implementation Readiness — 2026-12-06

## Decision and scope

This document is the implementation baseline for starting the DWH work on Azure. It does not provision paid Azure resources and does not change or migrate existing data.

The agreed lakehouse responsibilities are:

- **Bronze**: immutable/raw source data from OpenAQ, Open-Meteo and Kafka.
- **Silver**: the curated **Data Warehouse layer**: conformed dimensions, validated fact datasets, source lineage and DWH batch manifests, stored as Parquet/Delta-compatible datasets in ADLS Gen2.
- **Gold**: ML and analytics consumption products: reproducible training datasets, feature sets, predictions, model evaluations, analytical aggregates and dashboard-ready outputs.

The dedicated PostgreSQL OLAP database is the serving/query engine for the DWH, not a replacement for Silver. It remains fully separate from the PostgreSQL OLTP operations database. There must be no cross-database foreign keys, shared application credentials or direct cross-server joins.

## Current verified state

- Storage account: `egypthairqualitylake`, ADLS Gen2 / hierarchical namespace enabled.
- File systems present: `bronze`, `silver`, `gold`.
- Created and re-listed the empty versioned DWH folder structure under `silver/dwh/v1/` (10 dimensions, 6 facts, lineage and manifests). No existing Silver data was overwritten, moved or deleted.
- Entra ID login is active on the developer machine and the three file systems are visible.
- Existing uploaded lake data passed the previous path/count/size parity check (5,332 files). Representative Parquet files downloaded from all three layers passed SHA-256 comparison and Parquet read/schema checks.
- The canonical OLAP DDL is `postgres/olap/schema.sql`: 31 logical table parents across `core`, `weather`, `ml`, and `forecasting`; analytics views are in `analytics`.
- The four editable DWH ERDs and the four-page master diagram passed `scripts/verify_warehouse_erd.py`: 31/31 logical DWH tables covered.
- Targeted DWH/PostgreSQL unit tests passed: 24 passed.
- Existing OLAP bootstrap and Gold-to-OLAP loader are local Compose components. The loader currently reads `/opt/project-data/gold/hourly_measurements_v4`; it does **not** yet load a Silver DWH dataset from ADLS.
- The current Spark Silver job writes cleaned/deduplicated datasets to `/opt/project-data/silver/<dataset>`. These are curated ingestion outputs, but they are **not yet the agreed dimensional DWH facts/dimensions**.
- The existing Gold `hourly_measurements_v4` path is a legacy/current aggregate input to the OLAP loader. It must not be silently re-labelled as the new Silver DWH.
- No Azure Database for PostgreSQL Flexible Server was found in the subscription. The existing Azure Bicep template does not provision PostgreSQL Flexible Server and is explicitly marked incomplete/not production-ready.
- The Storage Account currently reports public network access enabled. Review and harden network access before production exposure.
- Docker Desktop Linux Engine was unavailable during this readiness pass. Therefore no live Compose database query, migration, or container runtime test was performed.
- The working tree already contains extensive user changes. No existing file was overwritten, no Git operation was performed, and no data was moved or deleted during this pass.

## Target Silver DWH layout

Use a versioned root to make the cutover reversible:

```text
silver/
  dwh/
    v1/
      dimensions/
        dim_date/
        dim_time/
        dim_governorate/
        dim_data_source/
        dim_metric/
        dim_aqi_standard/
        dim_aqi_category/
        dim_forecast_period/
        dim_monitoring_location/
        dim_sensor/
      facts/
        fact_air_quality_observation_hourly/
        fact_air_quality_governorate_hourly/
        fact_air_quality_model_hourly/
        fact_weather_observation_hourly/
        fact_weather_governorate_hourly/
        fact_weather_model_hourly/
      lineage/
        source_batch_registry/
      manifests/
        batch_id=<id>.json
```

The directory structure has been created empty in ADLS. No Parquet datasets or manifests have been published there yet. Publish a batch only after validation succeeds; include schema version, batch ID, source IDs, UTC time range, row counts, rejected/unmapped counts, file list, and checksums in its manifest. Do not store operational retry state or Airflow/Kafka runtime state in the DWH.

## Target data flow

1. Sources land unchanged in Bronze. MQTT is retained only as a future physical-sensor ingress and is not part of the current required pipeline.
2. Spark transforms Bronze into conformed DWH dimensions and fact datasets in Silver. Keep event instants in UTC; derive Cairo-local reporting keys using the IANA `Africa/Cairo` timezone database.
3. Run data-quality and referential-integrity gates before publishing the Silver batch manifest.
4. Load validated Silver batches idempotently into the separate OLAP PostgreSQL database. The OLTP database stores operational retries/reconciliation only.
5. ML and analytics jobs consume Silver and/or OLAP read interfaces and publish ML/analytics products to Gold.
6. Streamlit reads approved OLAP analytics views and Gold ML/analytics outputs. It must not connect to OLTP using OLAP credentials or vice versa.

## Required implementation work before first Azure DWH load

### A. Access and security
- Decide the Azure compute identity for Spark/Airflow. Prefer Managed Identity when workloads run on Azure; for local development use Entra ID developer login or a short-lived service-principal credential stored only in an ignored local environment file.
- Do not put client secrets, passwords, SAS tokens, account keys or connection strings in Git, notebooks, Docker images or documentation.
- Grant least-privilege data-plane roles scoped to the required file systems/paths. Verify read/write separately.
- Define private networking, private DNS, TLS and firewall rules for PostgreSQL Flexible Server and storage before production deployment.

### B. Silver DWH data contract
- Map each Silver dimensional DWH dataset to its matching canonical OLAP serving table, with explicit grain, primary/natural key, dimension surrogate-key strategy, types, units, nullability and schema version. Core dimensions and historical observation/model facts belong in Silver. Do not automatically mirror all 31 OLAP relations into Silver: ML governance metadata and prediction/forecast products must follow their separate Gold/OLAP contracts.
- Preserve source-scoped station/sensor identity. Do not invent monitoring locations or infer authoritative governorates from nearest centroids.
- Keep ground observations separate from provider/model estimates.
- Make batch publication atomic at the manifest level; use deterministic batch IDs and idempotent retries.
- Add schema, row-count, uniqueness, FK/dimension-coverage, UTC-hour alignment, unit, and source-lineage validation.

### C. Pipeline changes
- Add an ADLS Gen2 storage adapter and Spark ABFS OAuth configuration without removing local storage support.
- Change the dimensional DWH build to write the new Silver DWH layout.
- Refactor the current Gold-to-OLAP loader to read only committed Silver DWH manifests. Keep a compatibility path for the existing Gold loader until parity and reconciliation pass; do not dual-load the same facts.
- Move ML feature/training/prediction/evaluation outputs to Gold according to explicit contracts.
- Keep Spark streaming checkpoints in a separate durable checkpoint path, never inside Bronze/Silver/Gold business datasets.

### D. Azure OLAP serving database
- Design and cost-review a dedicated Azure Database for PostgreSQL Flexible Server for `egypt_air_warehouse`, separate from the OLTP server.
- Provision only after explicit approval of region, SKU, storage, backup/HA, networking and expected monthly cost.
- Apply the canonical bootstrap only to a fresh isolated database. Never apply `postgres/olap/schema.sql` to the legacy `airquality` database or the OLTP server.
- Migrate with backup/restore, schema validation, row counts, checksums and reconciliation before cutover.

## First implementation sequence

1. Confirm the Silver DWH table-to-dataset mapping and data contracts.
2. Confirm the chosen Azure identity and local-development authentication method.
3. Implement and test ADLS read/write in a temporary versioned prefix; do not overwrite the current Silver data.
4. Build one small end-to-end Silver DWH batch (dimensions + one fact) and validate it.
5. Load that batch into an isolated test OLAP PostgreSQL database; verify idempotency and reconciliation.
6. Expand to all DWH facts/dimensions, then wire Airflow scheduling.
7. Publish Gold ML/analytics outputs only after Silver DWH validation is green.
8. Physical sensor integration is outside this release scope.

## Current go/no-go

**GO for DWH design, data-contract work, local tests and a non-destructive ADLS integration spike.**

**NO-GO for Azure PostgreSQL provisioning, production cutover, disabling local storage, deleting local data, or changing the existing Silver/Gold datasets** until the cost/security review and the Silver DWH contract are approved.

## Acceptance criteria for the first DWH milestone

- Silver contains versioned Parquet dimension/fact datasets with a committed manifest.
- Every Silver row can be traced to source/batch lineage.
- Quality gates reject invalid references, invalid units, duplicate business keys and non-hour-aligned event timestamps.
- A committed Silver batch loads into isolated OLAP PostgreSQL idempotently.
- OLTP remains isolated and contains only operational state.
- Gold consumes validated Silver/OLAP data and contains ML/analytics products, not the canonical DWH source.
- Local fallback remains operational until cloud cutover is explicitly approved.
