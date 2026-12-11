from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[1]
ANALYTICS = REPO_ROOT / "06_Lakehouse_Storage" / "Analytics_Data"

AQI_SNAPSHOT = ANALYTICS / "aqi_snapshot.json"
RANKING_SNAPSHOT = ANALYTICS / "ranking_snapshot.json"
EAC4_SNAPSHOT = ANALYTICS / "cams_eac4_snapshot.json"
CROSS_SOURCE_KPIS = ANALYTICS / "cross_source_analysis" / "cross_source_kpis.json"

CATEGORY_NAMES = {
    "GOOD": "Good",
    "MODERATE": "Moderate",
    "USG": "Unhealthy for Sensitive Groups",
    "UNHEALTHY": "Unhealthy",
    "VERY_UNHEALTHY": "Very Unhealthy",
    "HAZARDOUS": "Hazardous",
}


@st.cache_data(ttl=900, show_spinner="Loading and validating the published dataset...")
def load_json(path_text: str, modified_ns: int) -> dict[str, Any]:
    del modified_ns
    path = Path(path_text)
    if not path.is_file():
        raise FileNotFoundError(f"Published dataset is not available: {path.name}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name} must contain a JSON object.")
    return payload


def read_snapshot(path: Path, expected_status: str = "passed") -> dict[str, Any]:
    stat = path.stat()
    payload = load_json(str(path), stat.st_mtime_ns)
    if payload.get("validation_status") != expected_status:
        raise ValueError(f"{path.name} is not marked as validated.")
    return payload


def page_intro(eyebrow: str, title: str, description: str) -> None:
    st.markdown(f'<div class="eyebrow">{eyebrow}</div>', unsafe_allow_html=True)
    st.title(title)
    st.markdown(f'<p class="page-description">{description}</p>', unsafe_allow_html=True)


def render_footer() -> None:
    st.markdown(
        """
        <div class="eaqi-footer">
          <span>EGYPT AIR QUALITY INTELLIGENCE</span>
          <span>Read-only public snapshot · Africa/Cairo</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
