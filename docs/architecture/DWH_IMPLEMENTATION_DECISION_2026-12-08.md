# EAQI DWH Implementation Decision — 2026-12-08

> **Reconciliation notice (2026-12-09):** The current hourly AQI monitoring Gold and the monthly CAMS analytics Gold are separate active Databricks products. The historical statement that Airflow-to-Databricks identity is unverified is stale: successful current DAG runs and a verified Viewer API account establish connectivity. The export DAGs now materialize snapshots from successful Databricks task outputs with validation and atomic replacement. This does not imply the canonical cross-source DWH schema freeze has been approved; it remains `SCHEMA_FREEZE_GO=NO`.

## Approved target

The active analytical warehouse is implemented with Azure Databricks Serverless, PySpark DataFrame API, Delta Lake on ADLS Gen2, and Unity Catalog.

### Responsibility boundaries

| Responsibility | Technology |
|---|---|
| Compute for Spark transformations | Azure Databricks Serverless |
| Cleaning, standardization, deduplication, joins, aggregations, dimensional modeling, ranking, and quality rules | PySpark DataFrame API |
| Durable analytical storage | Delta Lake on ADLS Gen2 |
| Table discovery, metadata, and governed access | Unity Catalog |
| SQL-shaped downstream analytical queries | Spark SQL, where useful |
| Workflow orchestration | Apache Airflow |
| Presentation | Streamlit consuming a published ranking snapshot |

No standalone Apache Hive Server or Hive Metastore is deployed. Unity Catalog is the governed catalog; Spark SQL is a query interface, not a replacement for PySpark transformations.

## Active analytics products

The monthly CAMS PM2.5 mart described below is the historical Analytics product. A separate hourly governorate AQI Gold product supports the operational monitoring/forecast dashboard; it has a distinct grain, source contract, freshness policy, and snapshot export. The two products are not merged into one fact table. The canonical cross-source DWH schema freeze remains `SCHEMA_FREEZE_GO=NO`.

- Domain: Analytics only. ML is parked.
- Grain: month × governorate × metric × source.
- Fact: fact_governorate_air_quality_monthly.
- Dimensions: dim_date, dim_governorate, dim_metric, dim_data_source.
- Product: ranking of Egyptian governorates by PM2.5 over the previous 12 complete months.
- Period currently validated: 2025-12-01 through 2026-11-30.
- Eligibility: all 12 months and at least 95% temporal and spatial coverage for every month.
- Ranking is computed with a PySpark Window function and is not persisted as a fact attribute.
- CAMS values are atmospheric model output, not ground-station observations or regulatory-certified measurements.

## Publication behavior

The Databricks publisher reads the validated monthly CSV using Spark, validates its grain and coverage, builds the Star Schema with PySpark, and writes each Delta target in overwrite mode. The source is a complete fixed-window snapshot, so overwrite is deliberate and makes retries idempotent. Each Delta table write is atomic at the table level; the manifest is published after read-after-write checks.

**Input boundary:** The current publisher consumes a curated monthly CAMS CSV. The DWH transformations from this monthly input onward are PySpark. The raw CAMS cell-time-series preparation (daily cell means, CAPMAS polygon assignment, latitude-band area weighting, and monthly governorate aggregation) was completed and validated upstream before upload. Moving that upstream raw-to-monthly stage into Databricks requires landing raw cell-level batches and spatial mapping in ADLS first.

The publisher registers the Delta locations in the existing Unity Catalog catalog/schema where the current principal has CREATE_TABLE permission. The workspace currently exposes catalog eaqi_databricks_workspace and schema default; use a dedicated schema when CREATE_SCHEMA is granted on the catalog.

## Published implementation status

- Publisher job ID: 823616020007830.
- Successful publisher run: 257298275057471; successful task run: 414921792762136.
- Delta read-after-write counts: 324 fact rows, dimensions with 12/27/1/1 rows, and 27 ranking rows.
- Six external Delta tables are registered in Unity Catalog.
- Publisher runs on Serverless with no Classic cluster or SQL Warehouse.

## PostgreSQL boundary and completed retirement

PostgreSQL remains only for operational OLTP and Airflow metadata. It is not the analytical warehouse and must not host DWH facts, dimensions, ranking views, or Gold loaders.

The PostgreSQL OLAP database, analytics schema, Gold loader, status API, service/container, volumes, and private network have been removed. The legacy processed_gold_batches ledger was dropped from operational OLTP. Historical service-registry entries for postgres-olap, anomaly-detector, and spark-gold are retained only as disabled audit records.

Operational OLTP and the independent Airflow metadata database remain intact and healthy. Existing unrelated Bronze/Silver/Gold data, raw files, and checkpoints were preserved.

## Streamlit handoff

The Analytics dashboard consumes a small, validated snapshot exported from the published Delta ranking. It does not connect to PostgreSQL or recompute DWH transformations.

- Export notebook: /Shared/eaqi/notebooks/export_governorate_ranking_snapshot.
- Export job ID: 15471607376558.
- Local snapshot: data/analytics/ranking_snapshot.json.
- Refresh command: python scripts/refresh_governorate_analytics_snapshot.py.
- The refresh script triggers the Serverless export job through the local Databricks CLI profile EAQI, waits for success, validates 27 ranking rows and 324 fact rows, and atomically replaces the local snapshot.
- The latest successful export run is 292612265324619.

Airflow-to-Databricks service-principal authentication is verified by successful current DAG runs. The monthly CAMS DAG remains manual because its rolling historical source window is refreshed deliberately, not because authentication is unverified. The DAG now retrieves the successful notebook export output, validates the snapshot, and atomically replaces the local consumer file. Do not add a SQL Warehouse solely to serve this dashboard.

## Safety constraints

- Databricks Serverless only; no Classic Compute.
- No SQL Warehouse unless separately approved.
- No PostgreSQL OLAP database, loader, or analytical schema.
- Preserve operational OLTP, Airflow metadata, and unrelated Bronze/Silver/Gold data.
- ML and hourly CAMS analytics remain parked until explicitly resumed; the separate hourly governorate AQI monitoring Gold remains active.
- No Git commit or push without explicit instruction.
