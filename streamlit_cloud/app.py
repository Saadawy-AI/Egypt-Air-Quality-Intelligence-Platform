"""Community Cloud entrypoint for the canonical EAQI Streamlit dashboard.

The actual dashboard code stays in 09_Consumption/Streamlit. This entrypoint only
resolves repository data paths and exposes the same seven pages as Docker port 18501.
The separate Platform Operations app is intentionally excluded, as it runs on port 18502.
"""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
STREAMLIT_SOURCE = REPO_ROOT / "09_Consumption" / "Streamlit"
ML_SOURCE = REPO_ROOT / "07_Machine_Learning"

for candidate in (str(STREAMLIT_SOURCE), str(ML_SOURCE)):
    if candidate not in sys.path:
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

# Run the original dashboard entrypoint; page implementations are not forked.
runpy.run_path(str(STREAMLIT_SOURCE / "app.py"), run_name="__main__")
