# EAQI — Canonical Streamlit Cloud Deployment

This deployment runs the **same original Streamlit application and page implementations** as the local Docker dashboard at `http://127.0.0.1:18501/`. The page code and visual system remain in `09_Consumption/Streamlit`; this folder contains only the Cloud entrypoint, deployment dependencies, and deployment notes.

## Streamlit Community Cloud settings

- Repository: `Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform`
- Branch: `main`
- Main file path: `streamlit_cloud/app.py`
- Python version: **3.13**
- Dependency file: `streamlit_cloud/requirements.txt`
- Secrets: none required for the read-only dashboard
- Public access: `This app is public and searchable`

**Python version note:** Community Cloud does not let an existing app change its Python runtime in place. The deployment was initially created with Python 3.14.11; if the app settings still show that version, record the app URL/settings, delete only the Streamlit app instance, and redeploy the same repository, branch, entrypoint, and custom subdomain with Python 3.13 selected in Advanced settings. Do not delete or modify the GitHub repository.

## Dashboard contents and navigation

The main landing view and seven pages match the local port 18501 dashboard. The Cloud entrypoint uses `st.navigation` with explicit labels that mirror Streamlit's local `Analysis_Dashboard.py` and `pages/` filenames. This prevents the hosted root page from appearing as the generic `app` item and keeps the page order and labels consistent:

- Egypt Overview
- AQI Snapshot & Hourly Outlook
- Approved Five-Day Forecast
- Experimental Five-Day PM2.5/PM10
- CAMS Model Research Explorer
- Historical CAMS EAC4
- Cross-Source Analytics
- Seasonal PM2.5 Trends

The separate Platform Operations dashboard is intentionally excluded. Locally, it runs in its own container on port 18502 and depends on private PostgreSQL/Airflow services; it is not part of the port 18501 application.

## Runtime and data scope

The original Streamlit page code, visual system, model loaders, and data-validation logic are reused directly from `09_Consumption/Streamlit`. The Cloud entrypoint maps repository artifacts to the same runtime paths used by the local dashboard.

The hosted dashboard does not start Docker, Airflow, PostgreSQL, Spark, Kafka, or Databricks services. It uses versioned snapshots and research artifacts committed to the repository. New source data appears after the corresponding artifacts are updated in GitHub and the app restarts.

The Five-Day AI Air Quality Forecast and CAMS Global Forecast Explorer retain their existing research-only status and provenance notices.

## Resource-conscious runtime

The Cloud dependency set is intentionally smaller than the full training environment, but it includes every library needed to deserialize the published artifacts. `catboost==1.2.8` is required by three CatBoostRegressor pipelines in the archived CAMS Global research cohort; the PM2.5 +48h pipeline uses ExtraTrees. Although the dashboard performs inference only, `joblib.load()` still needs the estimator package that was used to serialize each pipeline. Streamlit, pandas, NumPy, joblib, CatBoost, and scikit-learn are pinned to a tested compatibility set. Uvicorn is pinned to 0.56.0 to keep the async server runtime compatible with the resolved WebSockets 17.x dependency.

The 2024–2025 CAMS EAC4 research map is loaded once into a shared read-only cache, using only the required CSV columns. Seasonal daily profiles, national summaries, and coverage metrics are cached by source file version so widget interactions do not repeat the expensive group-by work. Cache entry limits prevent older source versions from accumulating in memory.
