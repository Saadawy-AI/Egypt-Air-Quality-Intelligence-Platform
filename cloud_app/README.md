# EAQI Public Streamlit App

This is the public, read-only Streamlit Community Cloud deployment for Egypt Air Quality Intelligence.

## Entrypoint

cloud_app/streamlit_app.py

## Deploy on Streamlit Community Cloud

- Repository: Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform
- Branch: main
- Main file path: cloud_app/streamlit_app.py
- Dependency file: cloud_app/requirements.txt
- Streamlit configuration: .streamlit/config.toml at the repository root
- Custom subdomain target: eaqi-egypt

The app reads only versioned snapshots under 06_Lakehouse_Storage/Analytics_Data/. It does not require secrets, database access, local Docker services, Airflow, or Databricks credentials.

## Public deployment scope

- National AQI monitor: validated 27-governorate provider snapshot.
- Governorate PM2.5 ranking: validated 12-month CAMS Global snapshot.
- Historical CAMS EAC4: January 2024 validated reanalysis extract.
- Data quality: cross-source coverage and explicit readiness blockers.
- About: platform architecture and methodology notes.

Internal Platform Operations, private runtime controls, and the experimental five-day model runtime are intentionally excluded.

## Snapshot semantics

This is a public snapshot-backed dashboard, not a live streaming endpoint. New data becomes visible after the relevant versioned analytics snapshots are updated in GitHub and Community Cloud rebuilds or refreshes the app. Model-derived values are not ground-station observations or regulatory-certified measurements.
