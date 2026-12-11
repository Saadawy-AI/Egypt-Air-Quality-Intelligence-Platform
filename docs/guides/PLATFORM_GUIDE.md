# Egypt Air Quality Intelligence Platform — Platform Guide

## Active architecture

The active analytical warehouse is:

Sources → Python ingestion → Azure Event Hubs → Azure Databricks Serverless → PySpark DataFrame transformations → Delta Lake on ADLS Gen2 → Unity Catalog → Streamlit Analytics snapshot.

The DWH is not PostgreSQL-based. PostgreSQL remains only for operational OLTP and Airflow metadata. No standalone Hive Server or Hive Metastore is deployed.

### Technology responsibilities

- Python: source ingestion and normalization.
- Event Hubs / Kafka protocol: event transport.
- Databricks Serverless: distributed Spark compute.
- PySpark DataFrame API: all DWH transformations, joins, aggregations, dimensions, facts, ranking, and data-quality checks.
- Delta Lake: durable analytical storage.
- Unity Catalog: table metadata and governed access.
- Spark SQL: downstream queries when SQL is the clearer interface.
- Airflow: orchestration.
- Streamlit: read-only presentation of the validated Delta ranking snapshot.

## Active Gold Analytics product

The current active Gold product is a monthly PM2.5 governorate Star Schema:

- Fact: fact_governorate_air_quality_monthly
- Dimensions: dim_date, dim_governorate, dim_metric, dim_data_source
- Grain: Month × Governorate × Metric × Source
- Reporting window: 2025-12-01 through 2026-11-30
- 27 governorates × 12 months = 324 fact rows
- 27 ranking rows

The 12-month mean is day-weighted. A governorate is eligible only when all 12 months pass at least 95% temporal and spatial coverage. The ranking is calculated with a PySpark Window function.

CAMS Global is atmospheric model output, not ground-station observation or regulatory-certified measurement.

The detailed model contract is in docs/architecture/dwh/GOVERNORATE_POLLUTION_STAR_SCHEMA_V1.md.

## Databricks publication

The publisher notebook is /Shared/eaqi/notebooks/governorate_monthly_analytics_v1 and its source is 04_Big_Data_Processing/Gold/Monthly/publish_governorate_monthly_gold.py.

- Publisher job ID: 823616020007830
- Delta root: abfss://gold@egypthairqualitylake.dfs.core.windows.net/eaqi/analytics/governorate_pollution_monthly/v1/
- Unity Catalog: eaqi_databricks_workspace.default

The notebook reads the validated source CSV with Spark, performs all transformations in PySpark, writes Delta snapshots in overwrite mode, validates the read-after-write row counts, and publishes the manifest last.

Current input boundary: the monthly CAMS CSV is already a validated upstream preparation product. The Databricks notebook performs the DWH model transformations in PySpark from that curated monthly input. Raw CAMS cell-time-series daily/spatial weighting was performed upstream; moving that stage into Databricks requires landing the raw cell-level batches and CAPMAS spatial mapping in ADLS first.
 Overwrite mode is deliberate because the current product is a complete fixed-window snapshot and must be safe to retry.

No Classic Compute or SQL Warehouse is used.

## Refresh the local Streamlit snapshot

Streamlit reads data/analytics/ranking_snapshot.json as a read-only mount. The JSON is exported from the authoritative Delta ranking table; Streamlit does not query PostgreSQL and does not recompute DWH transformations.

Run this from the Windows project root after Databricks CLI profile EAQI is authenticated:

python scripts/refresh_governorate_analytics_snapshot.py

The script triggers the Serverless export job, waits for success, validates the 27 ranking rows and 324 fact rows, then atomically replaces the local snapshot.

Export notebook: /Shared/eaqi/notebooks/export_governorate_ranking_snapshot
Export job ID: 15471607376558

## Local development services

The local Docker stack supports operational services, Airflow, Kafka, source ingestion, Spark development, and Streamlit. Local Bronze/Silver data and checkpoints remain under ./data. The active monthly Analytics DWH is published by Databricks; the legacy local hourly Gold loader and PostgreSQL OLAP stack are retired.

Useful commands:

- Validate Compose: docker compose config --quiet
- Start the stack: docker compose up -d --build
- Inspect services: docker compose ps -a
- Streamlit logs: docker compose logs -f streamlit streamlit-operations
- Refresh Analytics: python scripts/refresh_governorate_analytics_snapshot.py

Local endpoints:

- Analytics: http://localhost:18501
- Platform Operations: http://localhost:18502
- Airflow: http://localhost:8082
- Spark Master UI: http://localhost:8083
- Spark Worker UI: http://localhost:8081
- Kafka host bootstrap: localhost:9092

## PostgreSQL boundary

PostgreSQL OLAP, the database egypt_air_warehouse, its schema, loaders, status API, container, volumes, and private network have been removed. The old processed_gold_batches OLAP-loader ledger has also been retired from the OLTP schema.

Preserved PostgreSQL services:

- postgres: operational OLTP only.
- airflow-meta-postgres: Airflow metadata only.

Do not add analytical facts, dimensions, ranking views, or Gold loaders to either PostgreSQL service.

## ML and hourly analytics

ML and hourly Analytics are parked. Do not publish hourly Gold facts, hourly rankings, anomaly-detection windows, feature datasets, training snapshots, inference outputs, or model artifacts until explicitly resumed.

Existing raw files, unrelated Bronze/Silver/Gold paths, and checkpoints are preserved. Retired hourly code/data must not be treated as the active Analytics product.

## Local checks

Run:

python -m pytest tests/unit/postgres tests/postgres -q
python -m py_compile 04_Big_Data_Processing/Gold/Monthly/publish_governorate_monthly_gold.py scripts/refresh_governorate_analytics_snapshot.py 09_Consumption/Streamlit/app.py 09_Consumption/Streamlit/pages/03_Platform_Operations.py
docker compose config --quiet

The Streamlit AppTest passed with zero exceptions, three metrics, and one dataframe. Its health endpoint returned HTTP 200. PostgreSQL OLTP and Airflow metadata remained healthy after the OLAP removal.
