# Analytics Data

Curated consumer snapshots, reproducible CAMS EAC4 research extracts, and
provenance manifests that support local analytics and the Streamlit dashboards.

## Current implementation

- [Hourly AQI Gold publisher](../../04_Big_Data_Processing/Gold/AQI/)
- [Monthly Gold publisher](../../04_Big_Data_Processing/Gold/Monthly/)
- [AQI analytics snapshot exporter](../../08_Analytics/AQI_Analytics/)
- [Databricks AQI Gold Job definition](../../12_Infrastructure_DevOps/Databricks/jobs/aqi_gold_serverless.json)
- [Airflow data-pipeline DAG](../../05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py)
- [Seasonal CAMS EAC4 dashboard](../../09_Consumption/Streamlit/pages/07_Seasonal_Analytics.py)

## Versioning and runtime boundary

Selected, reviewable outputs (AQI/ranking snapshots, CAMS EAC4 analytical panels,
the 2024–2025 seasonal map research extract, and selected CAPMAS geometry
artifacts) are tracked with Git LFS to make the dashboards and research evidence
reproducible across clones. Use `git lfs pull` after cloning.

Generated scratch outputs, transient exports, incomplete cohorts and local
runtime state remain outside Git. Do not force-add new datasets or model outputs
without checking their provenance, licensing, retention needs and data contract.
The presence of an artifact in this folder does not qualify it as a production
forecast or ground-truth observation.
