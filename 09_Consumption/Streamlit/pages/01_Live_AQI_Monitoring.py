from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go

from ui import (
    apply_branding,
    csv_download,
    page_header,
    provenance_banner,
    reset_filters_button,
    safe_technical_details,
    source_footer,
    top_metadata,
)


logger = logging.getLogger("EAQIAQIMonitoring")
SNAPSHOT_PATH = Path(
    os.getenv("EAQI_AQI_SNAPSHOT_PATH", "/opt/eaqi-analytics/aqi_snapshot.json")
)

CATEGORY_LABELS = {
    "GOOD": "Good",
    "MODERATE": "Moderate",
    "USG": "Unhealthy for Sensitive Groups",
    "UNHEALTHY": "Unhealthy",
    "VERY_UNHEALTHY": "Very Unhealthy",
    "HAZARDOUS": "Hazardous",
}
POLLUTANT_LABELS = {
    "PM25": "Fine Particles (PM2.5)",
    "PM10": "Coarse Particles (PM10)",
    "NO2": "Nitrogen Dioxide (NO₂)",
    "CO": "Carbon Monoxide (CO)",
    "O3": "Ozone (O₃)",
    "SO2": "Sulfur Dioxide (SO₂)",
}
SUBINDEX_COLUMNS = [
    ("aqi_pm25", "PM2.5"),
    ("aqi_pm10", "PM10"),
    ("aqi_no2", "NO₂"),
    ("aqi_co", "CO"),
    ("aqi_o3", "O₃"),
    ("aqi_so2", "SO₂"),
]


CURRENT_REQUIRED_COLUMNS = {
    "current_rank",
    "governorate_code",
    "name_en",
    "name_ar",
    "overall_aqi",
    "category_code",
    "dominant_pollutant_code",
    "is_complete",
    "valid_subindex_count",
    "retrieved_at_cairo",
    "aqi_pm25",
    "aqi_pm10",
    "aqi_no2",
    "aqi_co",
    "aqi_o3",
    "aqi_so2",
}
SERIES_REQUIRED_COLUMNS = {
    "governorate_code",
    "event_time_utc",
    "event_time_cairo",
    "overall_aqi",
    "is_forecast",
}


def _validate_snapshot_rows(current_rows, series_rows) -> None:
    """Validate AQI snapshot structure without depending on a fixed series row count."""
    if not isinstance(current_rows, list) or len(current_rows) != 27:
        found = len(current_rows) if isinstance(current_rows, list) else "invalid"
        raise ValueError(
            f"Expected 27 governorates in the current AQI snapshot; found {found}."
        )
    if not isinstance(series_rows, list) or not series_rows:
        raise ValueError("AQI hourly series is empty or invalid.")

    for section, rows, required_columns in (
        ("current", current_rows, CURRENT_REQUIRED_COLUMNS),
        ("series", series_rows, SERIES_REQUIRED_COLUMNS),
    ):
        for row_number, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ValueError(f"AQI {section} row {row_number} is not an object.")
            missing = sorted(required_columns - set(row))
            if missing:
                raise ValueError(
                    f"AQI {section} row {row_number} is missing columns: {missing}"
                )

    governorate_codes = [
        str(row.get("governorate_code", "")).strip() for row in current_rows
    ]
    if any(not code for code in governorate_codes):
        raise ValueError("Current AQI snapshot contains a missing governorate code.")
    if len(set(governorate_codes)) != 27:
        raise ValueError("Current AQI snapshot contains duplicate governorates.")

    series_governorates = set()
    seen_hourly_grains = set()
    for row in series_rows:
        code = str(row.get("governorate_code", "")).strip()
        event_time = str(row.get("event_time_utc", "")).strip()
        if not code or not event_time:
            raise ValueError(
                "AQI series contains a missing governorate or event-time key."
            )
        series_governorates.add(code)
        grain = (code, event_time)
        if grain in seen_hourly_grains:
            raise ValueError(
                f"AQI series contains duplicate governorate-hour grain: {grain}."
            )
        seen_hourly_grains.add(grain)
    if len(series_governorates) != 27:
        raise ValueError(
            "AQI hourly series must cover all 27 governorates; "
            f"found {len(series_governorates)}."
        )


def _format_aqi(value) -> str:
    """Format nullable AQI values without leaking NaN into Streamlit metrics."""
    return "Unavailable" if pd.isna(value) else f"{float(value):.0f}"


@st.cache_data(ttl=300)
def load_snapshot(path_text: str, modified_ns: int):
    del modified_ns
    path = Path(path_text)
    if not path.is_file():
        raise FileNotFoundError(
            f"AQI snapshot is not available at {path}. "
            "Run scripts/refresh_aqi_snapshot.py after the Databricks AQI Gold job."
        )

    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("validation_status") != "passed":
        raise ValueError("AQI snapshot is not marked as validated.")
    current_rows = payload.get("current")
    series_rows = payload.get("series")
    _validate_snapshot_rows(current_rows, series_rows)

    current = pd.DataFrame.from_records(current_rows)
    series = pd.DataFrame.from_records(series_rows)
    for frame in (current, series):
        if "overall_aqi" in frame:
            frame["overall_aqi"] = pd.to_numeric(frame["overall_aqi"], errors="coerce")
        for field, _ in SUBINDEX_COLUMNS:
            if field in frame:
                frame[field] = pd.to_numeric(frame[field], errors="coerce")
    current["name_en"] = current["name_en"].astype("string").str.strip()
    current = current.sort_values(
        ["overall_aqi", "name_en"], ascending=[False, True]
    ).reset_index(drop=True)
    return payload, current, series


st.set_page_config(
    page_title="Live AQI Monitoring | EAQI",
    page_icon="🌫️",
    layout="wide",
)
apply_branding()
page_header(
    "AQI Snapshot & Hourly Outlook",
    "Governorate-level US AQI and pollutant sub-indices from the latest published CAMS Global model cycle.",
    section="OPERATIONAL MONITORING",
    badge="Validated Snapshot",
    badge_type="validated",
)
provenance_banner("VALIDATED PUBLICATION · PUBLISHED MODEL SNAPSHOT", "validated")

try:
    snapshot, current, series = load_snapshot(
        str(SNAPSHOT_PATH),
        SNAPSHOT_PATH.stat().st_mtime_ns if SNAPSHOT_PATH.exists() else 0,
    )
except Exception as exc:
    logger.exception("Could not load validated AQI Gold snapshot")
    st.error("Unable to load the published AQI snapshot from Databricks Gold.")
    st.info(
        "AQI data is sourced from Silver Delta. Transformations, classifications, and aggregations "
        "are processed in Azure Databricks Serverless with PySpark."
    )
    safe_technical_details("Technical details", exc)
    st.stop()

timezone_name = snapshot.get("reporting_timezone", "Africa/Cairo")
top_metadata(
    refresh=snapshot.get("generated_at_cairo") or "Not recorded",
    timezone=timezone_name,
    coverage="27 governorates · latest common model hour",
    data_type="CAMS Global modeled US AQI",
)
st.info(
    f"Latest common model hour across governorates: "
    f"{snapshot.get('latest_common_model_hour_cairo', '—')} ({timezone_name})"
)
freshness_retrieval_cairo = snapshot.get("earliest_retrieval_cairo") or snapshot.get(
    "latest_retrieval_cairo"
)
if freshness_retrieval_cairo:
    oldest_retrieval_time = pd.Timestamp(freshness_retrieval_cairo)
    if oldest_retrieval_time.tzinfo is None:
        oldest_retrieval_time = oldest_retrieval_time.tz_localize(timezone_name)
    source_age_minutes = max(
        0.0,
        (pd.Timestamp.now(tz=timezone_name) - oldest_retrieval_time).total_seconds()
        / 60.0,
    )
    freshness_limit = float(snapshot.get("source_freshness_threshold_minutes") or 180)
    if source_age_minutes > freshness_limit:
        st.info(
            f"Warning: the oldest governorate data is {source_age_minutes:.0f} minutes old; "
            f"it exceeds the freshness threshold of {freshness_limit:.0f} minutes. "
            "Displayed values come from the latest published model cycle and may not be current."
        )
    else:
        st.success(
            f"Age of the oldest source data across governorates: {source_age_minutes:.0f} minutes."
        )

valid_aqi = current.loc[current["overall_aqi"].notna()]
worst = valid_aqi.iloc[0] if not valid_aqi.empty else None
best = valid_aqi.iloc[-1] if not valid_aqi.empty else None
hazardous_count = int((current["category_code"] == "HAZARDOUS").sum())

m1, m2, m3, m4 = st.columns(4)
m1.metric(
    "Highest AQI",
    _format_aqi(worst["overall_aqi"]) if worst is not None else "Unavailable",
    worst["name_en"] if worst is not None else "No valid value",
)
m2.metric(
    "Lowest AQI",
    _format_aqi(best["overall_aqi"]) if best is not None else "Unavailable",
    best["name_en"] if best is not None else "No valid value",
)
m3.metric("Governorates with data", f"{len(current)} / 27")
m4.metric("Hazardous readings", f"{hazardous_count}")

st.subheader("Current AQI by Governorate")
ranking = current[
    [
        "current_rank",
        "governorate_code",
        "name_en",
        "overall_aqi",
        "category_code",
        "dominant_pollutant_code",
        "is_complete",
    ]
].copy()
ranking = ranking.rename(
    columns={
        "current_rank": "Rank",
        "governorate_code": "Governorate Code",
        "name_en": "Governorate",
        "overall_aqi": "US AQI",
        "category_code": "AQI Category",
        "dominant_pollutant_code": "Dominant Pollutant",
        "is_complete": "All Six Sub-indices Available",
    }
)
ranking["AQI Category"] = (
    ranking["AQI Category"].map(CATEGORY_LABELS).fillna("Unavailable")
)
ranking["Dominant Pollutant"] = (
    ranking["Dominant Pollutant"].map(POLLUTANT_LABELS).fillna("Not specified")
)
st.dataframe(ranking, width="stretch", hide_index=True)
ranking_plot = current.dropna(subset=["overall_aqi"]).sort_values(
    "overall_aqi", ascending=True
)
if not ranking_plot.empty:
    fig = px.bar(
        ranking_plot,
        x="overall_aqi",
        y="name_en",
        orientation="h",
        color="overall_aqi",
        color_continuous_scale=["#087f8c", "#e5b84b", "#d66a45", "#9b3657"],
        labels={"overall_aqi": "US AQI", "name_en": "Governorate"},
        title="Current Governorate US AQI Ranking",
    )
    fig.update_layout(
        height=760,
        template="plotly_white",
        margin={"l": 120, "r": 25, "t": 65, "b": 55},
        coloraxis_colorbar={"title": "US AQI"},
    )
    fig.update_traces(
        texttemplate="%{x:.0f}",
        textposition="outside",
        hovertemplate="<b>%{y}</b><br>US AQI: %{x:.0f}<extra></extra>",
    )
    st.plotly_chart(fig, width="stretch")
csv_download(
    ranking,
    label="Download AQI Ranking (CSV)",
    file_name="EAQI_governorate_aqi_snapshot.csv",
)

st.divider()
st.subheader("Governorate Details & Hourly Outlook")
governorate_options = current["name_en"].tolist()
default_governorate = str(
    worst["name_en"] if worst is not None else current.iloc[0]["name_en"]
)
selected_governorate = st.selectbox(
    "Select Governorate",
    governorate_options,
    index=governorate_options.index(default_governorate),
    key="live_selected_governorate",
)
reset_filters_button(
    {"live_selected_governorate": default_governorate},
    key="reset_live_governorate",
)
selected = current.loc[current["name_en"] == selected_governorate].iloc[0]
selected_code = selected["governorate_code"]

category_code = str(selected.get("category_code") or "")
category_ar = CATEGORY_LABELS.get(category_code, "Unavailable")
dominant_code = str(selected.get("dominant_pollutant_code") or "")
dominant_ar = POLLUTANT_LABELS.get(dominant_code, "Not specified")

a, b, c, d = st.columns(4)
a.metric("US AQI", _format_aqi(selected["overall_aqi"]))
b.metric("AQI Category", category_ar)
c.metric("Dominant Pollutant", dominant_ar)
d.metric(
    "Available Sub-indices", f"{int(selected.get('valid_subindex_count') or 0)} / 6"
)

subindices = []
for field, label in SUBINDEX_COLUMNS:
    value = selected.get(field)
    subindices.append(
        {
            "Sub-index": label,
            "AQI points": None if pd.isna(value) else round(float(value), 0),
        }
    )
st.markdown("**Pollutant Sub-indices**")
st.dataframe(pd.DataFrame(subindices), width="stretch", hide_index=True)

selected_series = series.loc[series["governorate_code"] == selected_code].copy()
if not selected_series.empty:
    selected_series = selected_series.sort_values("event_time_utc")
    csv_download(
        selected_series,
        label="Download Governorate Hourly Series (CSV)",
        file_name=f"EAQI_governorate_hourly_{selected_code}.csv",
    )
    selected_series["Cairo Time"] = selected_series["event_time_cairo"]
    selected_series["Historical / Current"] = selected_series.apply(
        lambda row: row["overall_aqi"] if not bool(row.get("is_forecast")) else None,
        axis=1,
    )
    selected_series["Forecast"] = selected_series.apply(
        lambda row: row["overall_aqi"] if bool(row.get("is_forecast")) else None,
        axis=1,
    )
    chart = selected_series.set_index("Cairo Time")[
        ["Historical / Current", "Forecast"]
    ]
    st.markdown("**Hourly Model History & Forecast — Cairo Time**")
    chart = chart.reset_index()
    chart["Cairo Time"] = pd.to_datetime(chart["Cairo Time"], utc=True, errors="coerce")
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=chart["Cairo Time"],
            y=chart["Historical / Current"],
            mode="lines+markers",
            name="Published / current",
            line={"color": "#087f8c", "width": 3},
            hovertemplate="%{x|%d %b %H:%M} Cairo<br>US AQI %{y:.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=chart["Cairo Time"],
            y=chart["Forecast"],
            mode="lines+markers",
            name="Hourly outlook",
            line={"color": "#d49a32", "width": 2, "dash": "dot"},
            hovertemplate="%{x|%d %b %H:%M} Cairo<br>US AQI %{y:.0f}<extra></extra>",
        )
    )
    fig.update_layout(
        height=340,
        template="plotly_white",
        hovermode="x unified",
        xaxis_title="Africa/Cairo",
        yaxis_title="US AQI (dimensionless)",
        margin={"l": 35, "r": 25, "t": 35, "b": 45},
    )
    st.plotly_chart(fig, width="stretch")
else:
    st.info("No time series is available for this governorate.")

retrieved_at = selected.get("retrieved_at_cairo")
st.caption(
    f"Model data retrieval time for this governorate: {retrieved_at or '—'} ({timezone_name})."
)

st.divider()
st.subheader("Data Sources & Methodology")
st.markdown(
    """
- **Overall index:** US AQI as supplied by Open-Meteo; it is not recalculated from instantaneous concentrations.
- **Pollutant sub-indices:** PM2.5, PM10, NO₂, CO, O₃, and SO₂.
- **Classification:** the six official US EPA AQI categories.
- **Time handling:** All displayed and reported times use Africa/Cairo. Original UTC timestamps are retained internally for accurate time-zone conversion.
- **Source:** CAMS Global through Open-Meteo. These are atmospheric model outputs, not ground-station observations or regulatory reference measurements.
- **Interpretation:** AQI is dimensionless, not a percentage. Averages across governorates must not be interpreted as an official national AQI.
"""
)
source = snapshot.get("source") or {}
reference_uri = source.get("reference_uri")
if reference_uri:
    st.caption(f"Source documentation: {reference_uri}")
source_footer(
    "Open-Meteo / CAMS Global; Delta Gold snapshot",
    limitation="Modeled US AQI and forecast outlook; not ground observations or regulatory measurements.",
)
