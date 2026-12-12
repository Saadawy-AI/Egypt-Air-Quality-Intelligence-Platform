"""Community Cloud entrypoint for the canonical EAQI Streamlit dashboard.

The hosted app reuses the exact page implementations used by the local Docker
dashboard at port 18501. Explicit page titles mirror the local entrypoint name
(Analysis_Dashboard.py) and the local pages/ filenames, avoiding the generic
"app" label produced by Community Cloud's nested app.py entrypoint.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[1]
STREAMLIT_SOURCE = REPO_ROOT / "09_Consumption" / "Streamlit"
ML_SOURCE = REPO_ROOT / "07_Machine_Learning"

# Keep the dashboard's own modules ahead of ML helpers and any similarly
# named modules supplied by the runtime. Streamlit navigation executes source
# pages from a separate directory, so this order must be explicit.
for candidate in (str(ML_SOURCE), str(STREAMLIT_SOURCE)):
    if candidate in sys.path:
        sys.path.remove(candidate)
    sys.path.insert(0, candidate)

ANALYTICS = REPO_ROOT / "06_Lakehouse_Storage" / "Analytics_Data"
CURRENT_FORECAST = REPO_ROOT / "06_Lakehouse_Storage" / "Forecasts_Data" / "current"
RESEARCH_MODELS = REPO_ROOT / "07_Machine_Learning" / "Models" / "research" / "cams_global_forecast"
PILOT_MODEL = RESEARCH_MODELS / "cams_global_forecast_20261110_20261117_v3"
EXTENSION_MODEL = RESEARCH_MODELS / "cams_global_forecast_extension_20261118_20261125_v1"
RESEARCH_STAGING = ANALYTICS / "staging" / "research"


def set_default_path(variable: str, path: Path) -> None:
    # Existing Docker/host overrides always take precedence.
    os.environ.setdefault(variable, str(path))


set_default_path("EAQI_ANALYTICS_SNAPSHOT_PATH", ANALYTICS / "ranking_snapshot.json")
set_default_path("EAQI_AQI_SNAPSHOT_PATH", ANALYTICS / "aqi_snapshot.json")
set_default_path("EAQI_CAMS_EAC4_SNAPSHOT_PATH", ANALYTICS / "cams_eac4_snapshot.json")
set_default_path(
    "EAQI_CAMS_EAC4_RESEARCH_MAP_PATH",
    ANALYTICS / "cams_eac4_map_research_2024_2025.csv",
)
set_default_path("EAQI_CAPMAS_GEOJSON_PATH", ANALYTICS / "capmas_governorates_2017_validated.geojson")
set_default_path("EAQI_CROSS_SOURCE_ANALYTICS_DIR", ANALYTICS / "cross_source_analysis")
set_default_path(
    "EAQI_RESEARCH_DAILY_FORECAST_PATH",
    CURRENT_FORECAST / "current_eaqi_daily_pm25_pm10_aqi_5day_all_governorates.csv",
)
set_default_path("EAQI_RESEARCH_DAILY_MANIFEST_PATH", CURRENT_FORECAST / "run_manifest.json")
set_default_path("EAQI_RESEARCH_MODEL_DIR", PILOT_MODEL)
set_default_path("EAQI_RESEARCH_SAMPLES_PATH", PILOT_MODEL / "supervised_governorate_samples.csv")
set_default_path(
    "EAQI_RESEARCH_SOURCE_MANIFEST_PATH",
    RESEARCH_STAGING / "cams_global_forecast_vintage_pilot_20261110_20261117_v3" / "manifest.json",
)
set_default_path("EAQI_RESEARCH_EXTENSION_MODEL_DIR", EXTENSION_MODEL)
set_default_path(
    "EAQI_RESEARCH_EXTENSION_SOURCE_MANIFEST_PATH",
    RESEARCH_STAGING / "cams_global_forecast_vintage_extension_20261118_20261125_v1" / "manifest.json",
)

# Match the local Analysis_Dashboard.py + pages/ navigation exactly.
# The source pages themselves are executed; no second dashboard implementation
# or separate Platform Operations page is introduced here.
navigation_pages = [
    st.Page(
        str(STREAMLIT_SOURCE / "app.py"),
        title="Analysis Dashboard",
        default=True,
    ),
    st.Page(
        str(STREAMLIT_SOURCE / "pages" / "01_Live_AQI_Monitoring.py"),
        title="Live AQI Monitoring",
    ),
    st.Page(
        str(STREAMLIT_SOURCE / "pages" / "02_Five_Day_AI_Air_Quality_Forecast.py"),
        title="Five Day AI Air Quality Forecast",
    ),
    st.Page(
        str(STREAMLIT_SOURCE / "pages" / "03_Published_AI_Air_Quality_Forecast.py"),
        title="Published AI Air Quality Forecast",
    ),
    st.Page(
        str(STREAMLIT_SOURCE / "pages" / "04_CAMS_Global_Forecast_Explorer.py"),
        title="CAMS Global Forecast Explorer",
    ),
    st.Page(
        str(STREAMLIT_SOURCE / "pages" / "05_Historical_CAMS_EAC4_Analysis.py"),
        title="Historical CAMS EAC4 Analysis",
    ),
    st.Page(
        str(STREAMLIT_SOURCE / "pages" / "06_Multi_Source_Air_Quality_Analytics.py"),
        title="Multi Source Air Quality Analytics",
    ),
    st.Page(
        str(STREAMLIT_SOURCE / "pages" / "07_Seasonal_Air_Quality_Trends.py"),
        title="Seasonal Air Quality Trends",
    ),
]

selected_page = st.navigation(navigation_pages, position="sidebar", expanded=True)
selected_page.run()
