# EAQI Gold Domain Architecture — Active Phase

> **Reconciliation notice (2026-12-09):** This document's original scope statement predates the operational hourly governorate AQI Gold product. The active architecture now contains two independent products: (1) hourly governorate AQI Gold for monitoring/forecast presentation, and (2) monthly CAMS Global PM2.5 Star Schema Gold for historical analytics. They have separate grains, source semantics, manifests, and dashboard snapshots. ML remains parked. See `docs/reports/IMPLEMENTATION_REMEDIATION_2026-12-09.md` for the verified implementation status and remaining gates.

**Decision date:** 2026-12-08  
**Status:** Implemented and published  
**Active scope:** Monthly CAMS PM2.5 Analytics Gold plus separate hourly governorate AQI monitoring Gold. ML is parked.

## 1. Active decision

The Gold layer publishes two independent products: (1) a monthly CAMS PM2.5 Star Schema and governorate ranking over the latest 12 complete calendar months, and (2) an hourly governorate AQI monitoring/forecast fact and consumer snapshot. Their contracts and manifests are separate.

The active model contains exactly one fact and four dimensions:

- Fact: fact_governorate_air_quality_monthly
- Dimensions: dim_date, dim_governorate, dim_metric, dim_data_source
- Grain: Month × Governorate × Metric × Source

The hourly AQI Gold fact is an operational monitoring product with its own contract; it is not an hourly extension of the monthly CAMS Star Schema. Hourly CAMS PM2.5 analytics, hourly ranking, and hourly anomaly detection remain parked.

## 2. Approved technology architecture

Sources → Python ingestion → Azure Event Hubs → Azure Databricks Serverless → PySpark DataFrame transformations → Delta Lake on ADLS Gen2 → Unity Catalog → Streamlit Analytics snapshot.

Responsibilities:

- Azure Databricks Serverless is the Spark compute environment.
- PySpark DataFrame API performs all DWH transformations: cleaning, standardization, missing-value handling, deduplication, joins, aggregations, dimensional modeling, ranking, and data-quality checks.
- Delta Lake on ADLS Gen2 is the persistent analytical storage.
- Unity Catalog governs table metadata and discovery.
- Spark SQL may be used for downstream queries where SQL is the clearer interface; it is not the transformation engine.
- Airflow orchestrates workflows.
- Streamlit reads a validated ranking snapshot exported from the Delta ranking table.
- PostgreSQL remains only for operational OLTP and the independent Airflow metadata service.

No standalone Hive Server or Hive Metastore is deployed. No Classic Compute or SQL Warehouse is used.

## 3. Active storage and catalog

Delta Gold root:

abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/analytics/governorate_pollution_monthly/v1/

Unity Catalog namespace:

eaqi_databricks_workspace.default

Registered external tables:

- eaqi_dim_date
- eaqi_dim_governorate
- eaqi_dim_metric
- eaqi_dim_data_source
- eaqi_fact_governorate_air_quality_monthly
- eaqi_vw_governorate_pollution_ranking_12m

The existing catalog principal has CREATE_TABLE permission in the default schema. A dedicated schema can be introduced after CREATE_SCHEMA is granted on the catalog.

## 4. Reporting and data-quality contract

- Pollutant: PM2.5.
- Unit: μg/m³.
- Reporting period: 2025-12-01 through 2026-11-30.
- Source: Open-Meteo / CAMS Global atmospheric model output.
- Governorate boundaries: CAPMAS Admin Level 1, 2017 vintage.
- Candidate CAMS grid cells: 565 across 27 governorates.
- Monthly fact rows: 324 (27 governorates × 12 months).
- Ranking rows: 27.

The 12-month average is day-weighted:

SUM(sum_daily_average_value) / SUM(valid_day_count)

Each governorate must have all 12 months, and each month must pass at least 95% temporal and spatial coverage. Ranking uses a PySpark Window function; rank is not stored as a fact attribute.

CAMS Global is atmospheric model output, not ground-station observation or regulatory-certified data. OpenAQ ground observations are not mixed into this CAMS monthly fact.

## 5. Published implementation

Publisher source: scripts/publish_governorate_monthly_gold.py  
Workspace notebook: /Shared/eaqi/notebooks/governorate_monthly_analytics_v1  
Publisher job ID: 823616020007830  
Successful job run: 257298275057471  
Successful task run: 414921792762136

The publisher reads the validated monthly CSV with Spark, performs all transformations in PySpark, writes the four dimensions, fact, and ranking as Delta, registers the six products in Unity Catalog, validates read-after-write counts, and publishes the manifest last.

Each complete fixed-window snapshot uses Delta overwrite mode. This makes retries idempotent and prevents duplicate dimensions/facts. The manifest write is also overwrite-enabled.

Verified read-after-write counts:

- dim_date: 12
- dim_governorate: 27
- dim_metric: 1
- dim_data_source: 1
- fact: 324
- ranking: 27

## 6. Streamlit consumer

The Analytics dashboard reads data/analytics/ranking_snapshot.json. The snapshot is exported from the authoritative Delta ranking table; Streamlit does not connect to PostgreSQL or recompute DWH transformations.

Export notebook: /Shared/eaqi/notebooks/export_governorate_ranking_snapshot  
Export job ID: 15471607376558  
Refresh command: python scripts/refresh_governorate_analytics_snapshot.py

The refresh script triggers the Serverless export job, waits for success, validates 27 ranking rows and 324 fact rows, then atomically replaces the local snapshot. No Databricks credential is stored in the Streamlit container.

## 7. PostgreSQL and retired services

The PostgreSQL OLAP database, analytics schema, Gold loader, status API, service/container, volumes, and private network have been removed. The legacy processed_gold_batches ledger was dropped from operational OLTP by migration.

The old local hourly Spark Gold service and anomaly detector were removed from Compose. Their service-registry records remain disabled for historical audit. The old hourly aggregation source and its reconciliation audit were moved to archive/legacy_hourly_gold.

Preserved:

- Operational PostgreSQL OLTP database and its data.
- Independent Airflow metadata PostgreSQL service and volume.
- Existing unrelated Bronze/Silver/Gold raw paths and checkpoints.
- Historical files not belonging to the retired PostgreSQL OLAP database.

## 8. ML and hourly analytics status

ML is parked. Do not publish ML feature datasets, training snapshots, inference outputs, model artifacts, or model lifecycle records until explicitly resumed.

Hourly CAMS analytics and hourly anomaly detection are parked. The separate hourly governorate AQI monitoring Gold remains active. Existing raw timestamps and old local hourly data may remain for historical/source compatibility.

## 9. Historical design references

Earlier versions of this document described a broad hourly PostgreSQL warehouse, a ten-dimension schema, six hourly facts, ML governance tables, and PostgreSQL analytics views. That architecture was superseded on 2026-12-08 and must not be used for new implementation work.

The active source of truth is:

- docs/architecture/gold_domain_contract_v1.yaml
- docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md
- README.md
