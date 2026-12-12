"""Keep Community Cloud page labels aligned with the local dashboard."""
from __future__ import annotations

import ast
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
APP_PATH = REPO_ROOT / "streamlit_cloud" / "app.py"

EXPECTED_TITLES = [
    "Analysis Dashboard",
    "Live AQI Monitoring",
    "Five Day AI Air Quality Forecast",
    "Published AI Air Quality Forecast",
    "CAMS Global Forecast Explorer",
    "Historical CAMS EAC4 Analysis",
    "Multi Source Air Quality Analytics",
    "Seasonal Air Quality Trends",
]


def test_cloud_navigation_titles_match_local_dashboard() -> None:
    tree = ast.parse(APP_PATH.read_text(encoding="utf-8"))
    page_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "st"
        and node.func.attr == "Page"
    ]
    actual_titles = [
        next(
            keyword.value.value
            for keyword in node.keywords
            if keyword.arg == "title" and isinstance(keyword.value, ast.Constant)
        )
        for node in page_calls
    ]
    assert actual_titles == EXPECTED_TITLES


def test_cloud_navigation_uses_canonical_local_scripts() -> None:
    source = APP_PATH.read_text(encoding="utf-8")
    assert 'STREAMLIT_SOURCE / "app.py"' in source
    for filename in (
        "01_Live_AQI_Monitoring.py",
        "02_Five_Day_AI_Air_Quality_Forecast.py",
        "03_Published_AI_Air_Quality_Forecast.py",
        "04_CAMS_Global_Forecast_Explorer.py",
        "05_Historical_CAMS_EAC4_Analysis.py",
        "06_Multi_Source_Air_Quality_Analytics.py",
        "07_Seasonal_Air_Quality_Trends.py",
    ):
        assert f'"{filename}"' in source
    assert "selected_page.run()" in source
