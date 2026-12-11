# EAQI — Canonical Streamlit Cloud Deployment

This folder deploys the **same Streamlit application and page implementations** used by the local Docker service at `http://127.0.0.1:18501/`.

The files here are thin launch wrappers only. They call the canonical application code in `09_Consumption/Streamlit`; they do not fork or reimplement dashboard pages.

## Streamlit Community Cloud settings

- Repository: `Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform`
- Branch: `main`
- Main file path for the existing app URL: `cloud_app/streamlit_app.py`
- Python: `3.11`
- Secrets: none required for the read-only dashboard

## Dashboard contents

The main landing view and seven pages match the local port 18501 dashboard:

- Governorate PM2.5 Ranking (main view)
- Live AQI Monitoring
- Five-Day AI Air Quality Forecast
- Published AI Air Quality Forecast
- CAMS Global Forecast Explorer
- Historical CAMS EAC4 Analysis
- Multi-Source Air Quality Analytics
- Seasonal Air Quality Trends

The separate Platform Operations dashboard is intentionally excluded. Locally, it runs in its own container on port 18502 and depends on private PostgreSQL/Airflow services; it is not part of the port 18501 application.

## Runtime and data scope

The original Streamlit page code, visual system, model loaders and data-validation logic are reused. The entrypoint maps each original `/opt/eaqi-*` data path to the corresponding repository artifact for Community Cloud.

The cloud deployment uses the versioned snapshots and research model artifacts committed to this repository. It does not start Docker, Airflow, PostgreSQL, Spark, Kafka, or Databricks services. New source data appears in the hosted dashboard after the corresponding artifacts are updated in the repository and the app restarts.

The Five-Day AI Air Quality Forecast remains research-only and keeps its existing experimental-status and provenance notices.
