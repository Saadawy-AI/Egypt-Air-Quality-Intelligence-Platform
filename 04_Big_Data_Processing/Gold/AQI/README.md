# Hourly AQI Gold Publisher

This is the Databricks Serverless/PySpark publisher for the separate hourly governorate AQI monitoring Gold domain.

- publish_governorate_aqi_gold.py publishes provider-supplied US AQI and six pollutant sub-indices into the AQI Delta Gold model.
- The independent 48-hour forecast and 24-hour history window is validated for all 27 governorates before publication.
- The publisher preserves source freshness, batch lineage, source metadata and the fail-closed manifest contract.

It does not recompute US AQI from pollutant concentrations and does not change the monthly PM2.5 Star Schema. The workspace notebook path remains /Shared/eaqi/notebooks/governorate_aqi_gold_v1.
