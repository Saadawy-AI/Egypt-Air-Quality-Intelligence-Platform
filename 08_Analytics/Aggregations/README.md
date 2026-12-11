# Aggregations

Monthly PM2.5, CAMS EAC4 and cross-source aggregations with distinct grains/contracts.

## Current implementation

- [infra/databricks/jobs/](../../12_Infrastructure_DevOps/Databricks/jobs/)
- [09_Consumption/Streamlit/pages/03_Cross_Source_Analytics.py](../../09_Consumption/Streamlit/pages/03_Cross_Source_Analytics.py)

## Compatibility boundary

The consumer page is maintained in the canonical 09_Consumption/Streamlit layer. Compose, Dockerfile and CI references are updated to that location.
