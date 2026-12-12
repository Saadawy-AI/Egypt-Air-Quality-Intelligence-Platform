from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st
import plotly.express as px

from cams_eac4_research_data import (
    load_cams_eac4_map_dates,
    load_cams_eac4_map_frame,
    load_cams_eac4_map_periods,
)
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


logger = logging.getLogger("EAQICAMSEAC4")
SNAPSHOT_PATH = Path(
    os.getenv(
        "EAQI_CAMS_EAC4_SNAPSHOT_PATH", "/opt/eaqi-analytics/cams_eac4_snapshot.json"
    )
)
MAP_RESEARCH_PATH = Path(
    os.getenv(
        "EAQI_CAMS_EAC4_RESEARCH_MAP_PATH",
        "/opt/eaqi-analytics/cams_eac4_map_research_2024_2025.csv",
    )
)
MAP_RESEARCH_MANIFEST_PATH = MAP_RESEARCH_PATH.with_name(
    "cams_eac4_map_research_2024_2025_manifest.json"
)
DISCLAIMER = (
    "CAMS EAC4 is a modeled atmospheric reanalysis, not ground-station observations, "
    "not regulatory reference measurements, and not a forecast."
)


@st.cache_data(ttl=300)
def load_snapshot(path_text: str, modified_ns: int):
    del modified_ns
    path = Path(path_text)
    if not path.is_file():
        raise FileNotFoundError(
            f"CAMS EAC4 snapshot is unavailable at {path}. "
            "Run the Airflow DAG eaqi_cams_eac4_gold_refresh to publish it."
        )
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("validation_status") != "passed":
        raise ValueError("CAMS EAC4 snapshot is not marked as validated.")
    if payload.get("independent_monthly_verification") != "passed":
        raise ValueError("Independent Monthly Gold verification has not passed.")

    hourly = pd.DataFrame.from_records(payload.get("hourly") or [])
    daily = pd.DataFrame.from_records(payload.get("daily") or [])
    monthly = pd.DataFrame.from_records(payload.get("monthly") or [])
    expected = {"hourly": 6696, "daily": 837, "monthly": 27}
    actual = {"hourly": len(hourly), "daily": len(daily), "monthly": len(monthly)}
    if actual != expected:
        raise ValueError(
            f"Snapshot row-count mismatch: expected {expected}, got {actual}."
        )
    if monthly["governorate_code"].astype(str).nunique() != 27:
        raise ValueError("Monthly snapshot does not contain 27 unique governorates.")

    for frame in (hourly, daily, monthly):
        for column in frame.columns:
            if any(
                token in column.lower()
                for token in (
                    "pm25",
                    "coverage",
                    "effective_grid",
                    "observed_",
                    "complete_",
                    "expected_",
                )
            ):
                frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return payload, hourly, daily, monthly


def load_research_map_data(path_text: str, modified_ns: int) -> pd.DataFrame:
    """Return the shared read-only CAMS frame (filtered copies are made below)."""
    return load_cams_eac4_map_frame(path_text, modified_ns)


@st.cache_data(ttl=300)
def load_research_map_manifest(path_text: str, modified_ns: int) -> dict:
    del modified_ns
    path = Path(path_text)
    if not path.is_file():
        raise FileNotFoundError(
            f"Research map provenance manifest is unavailable at {path}."
        )
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("status") != "RESEARCH_ONLY_NOT_VALIDATED_GOLD_NOT_PRODUCTION":
        raise ValueError(
            "Research map extension does not carry the expected research-only status."
        )
    return manifest


def first_column(frame: pd.DataFrame, candidates: list[str]) -> str | None:
    return next((name for name in candidates if name in frame.columns), None)


st.set_page_config(
    page_title="Historical CAMS EAC4 Analysis | EAQI", page_icon="🌍", layout="wide"
)
apply_branding()
page_header(
    "Historical CAMS EAC4",
    "Governorate-level PM2.5 reanalysis history, seasonal profiles, and monthly rankings.",
    section="HISTORICAL ANALYSIS",
)

try:
    payload, hourly, daily, monthly = load_snapshot(
        str(SNAPSHOT_PATH),
        SNAPSHOT_PATH.stat().st_mtime_ns if SNAPSHOT_PATH.exists() else 0,
    )
except Exception as exc:
    logger.exception("Unable to load validated CAMS EAC4 Gold snapshot")
    st.error("Unable to load the published CAMS EAC4 products from Delta Gold.")
    st.info(
        "Data is read from a consumer snapshot exported by Databricks after independent validation. "
        "This page does not read from PostgreSQL or run ML training."
    )
    safe_technical_details("Technical details", exc)
    st.stop()

source = payload.get("source") or {}
st.info(DISCLAIMER)
st.caption(
    f"Period: {payload.get('period_start', '—')} → {payload.get('period_end', '—')} | "
    f"Reporting timezone: {payload.get('reporting_timezone', 'Africa/Cairo')} | "
    f"Last export: {payload.get('generated_at_utc', '—')} UTC"
)
top_metadata(
    refresh=payload.get("generated_at_utc") or "Not recorded",
    timezone=payload.get("reporting_timezone", "Africa/Cairo"),
    coverage="27 governorates · 3-hourly / daily / monthly CAMS EAC4",
    data_type="CAMS EAC4 modeled reanalysis",
)

hourly_time = first_column(
    hourly, ["valid_time_cairo", "local_datetime", "valid_time_local", "valid_time_utc"]
)
hourly_value = first_column(
    hourly, ["pm25_ug_m3", "mean_pm25_ug_m3", "average_pm25_ug_m3"]
)
daily_date = first_column(daily, ["local_date", "date", "day"])
daily_value = first_column(
    daily,
    [
        "daily_mean_pm25_ug_m3",
        "mean_pm25_ug_m3",
        "avg_pm25_ug_m3",
        "daily_avg_pm25_ug_m3",
    ],
)
monthly_value = first_column(monthly, ["monthly_mean_daily_pm25_ug_m3"])
gov_name = first_column(monthly, ["governorate_name", "name_en", "governorate"])
gov_code = first_column(monthly, ["governorate_code"])

if not hourly_value or not daily_value or not monthly_value or not gov_code:
    st.error(
        "Gold schema differs from the dashboard contract; refusing to guess metric columns."
    )
    st.write(
        {
            "hourly_columns": list(hourly.columns),
            "daily_columns": list(daily.columns),
            "monthly_columns": list(monthly.columns),
        }
    )
    st.stop()

monthly = monthly.copy()
monthly[gov_code] = monthly[gov_code].astype(str)
if gov_name is not None:
    monthly[gov_name] = monthly[gov_name].astype("string").str.strip()
if gov_name is None:
    monthly["_governorate_label"] = monthly[gov_code]
    gov_name = "_governorate_label"
governorates = monthly.sort_values(gov_name)[[gov_code, gov_name]].drop_duplicates()
labels = {str(row[gov_code]): str(row[gov_name]) for _, row in governorates.iterrows()}

latest_hour = hourly[hourly_time].max() if hourly_time else "—"
m1, m2, m3, m4 = st.columns(4)
m1.metric("Governorates", "27")
m2.metric("3-hourly Records", f"{len(hourly):,}")
m3.metric("Daily Records", f"{len(daily):,}")
m4.metric("Monthly Records", f"{len(monthly):,}")
st.caption(f"Latest timestamp in 3-hourly Gold: {latest_hour}")


st.divider()
st.subheader("Interactive Governorate PM2.5 Map")
st.caption(
    "Values are three-hourly CAMS EAC4 model estimates aggregated to governorate level."
)

map_hourly = hourly.copy()
map_data_mode = "Validated January 2024 Gold snapshot"
if MAP_RESEARCH_PATH.is_file() and MAP_RESEARCH_MANIFEST_PATH.is_file():
    try:
        # Keep the research-only provenance check, but do not render internal QA notes.
        load_research_map_manifest(
            str(MAP_RESEARCH_MANIFEST_PATH),
            MAP_RESEARCH_MANIFEST_PATH.stat().st_mtime_ns,
        )
        map_hourly = load_research_map_data(
            str(MAP_RESEARCH_PATH), MAP_RESEARCH_PATH.stat().st_mtime_ns
        )
        map_data_mode = "Extended 2024–2025 map"
        st.info(
            "The interactive map includes all available months in 2024 and 2025 from the "
            "CAMS EAC4 extended dataset. Governorate Deep Dive, Monthly Gold and EDA below "
            "continue to use the validated January 2024 snapshot."
        )
    except Exception as exc:
        logger.info("Unable to load the CAMS EAC4 multi-year map extension: %s", exc)
        map_hourly = hourly.copy()
        st.info(
            "The 2024–2025 map extension could not be loaded. "
            "The map has fallen back to the validated January 2024 Gold snapshot."
        )

# These shared filters are selected once and reused by both the map and deep dive.
if map_data_mode == "Extended 2024–2025 map":
    period_options = load_cams_eac4_map_periods(
        str(MAP_RESEARCH_PATH), MAP_RESEARCH_PATH.stat().st_mtime_ns
    )
elif "local_period_code" in map_hourly.columns:
    period_frame = (
        map_hourly[
            ["local_period_code"]
            + (
                ["local_period_label"]
                if "local_period_label" in map_hourly.columns
                else []
            )
        ]
        .dropna()
        .drop_duplicates()
        .sort_values("local_period_code")
    )
    period_options = tuple(
        (
            str(row["local_period_code"]),
            str(row["local_period_label"])
            if "local_period_label" in row.index
            else str(row["local_period_code"]),
        )
        for _, row in period_frame.iterrows()
    )
else:
    period_options = ()

period_labels = ["All Periods"]
period_code_by_label = {}
for code, label in period_options:
    if label not in period_code_by_label:
        period_labels.append(label)
        period_code_by_label[label] = code

st.markdown("**Shared Analysis Filters**")
filter_governorate, filter_period = st.columns(2)
st.session_state.setdefault(
    "cams_selected_governorate", governorates[gov_code].astype(str).tolist()[0]
)
st.session_state.setdefault("cams_shared_period", period_labels[0])
with filter_governorate:
    selected_code = st.selectbox(
        "Select Governorate",
        governorates[gov_code].astype(str).tolist(),
        format_func=lambda code: labels.get(str(code), str(code)),
        key="cams_selected_governorate",
    )
with filter_period:
    selected_period = st.selectbox(
        "Local 8-hour Period",
        period_labels,
        key="cams_shared_period",
    )
selected_period_code = period_code_by_label.get(selected_period)
reset_filters_button(
    {
        "cams_selected_governorate": governorates[gov_code].astype(str).tolist()[0],
        "cams_shared_period": period_labels[0],
    },
    key="reset_cams_historical_filters",
)
st.caption(
    "The selected governorate is used in the deep dive, and the selected 8-hour period "
    "is shared by the map and the 3-hourly analysis. Daily and monthly Gold summaries "
    "retain their full-day/month aggregation."
)

map_left, map_right = st.columns([1, 2])
if map_data_mode == "Extended 2024–2025 map":
    map_dates = list(
        load_cams_eac4_map_dates(
            str(MAP_RESEARCH_PATH), MAP_RESEARCH_PATH.stat().st_mtime_ns
        )
    )
else:
    map_dates = (
        sorted(map_hourly["local_date"].dropna().astype(str).unique().tolist())
        if "local_date" in map_hourly.columns
        else []
    )
if not map_dates:
    st.info("No local dates are available to build the map.")
else:
    with map_left:
        available_years = sorted({date[:4] for date in map_dates})
        map_year = st.selectbox(
            "Year", available_years, index=len(available_years) - 1, key="cams_map_year"
        )
        year_dates = [date for date in map_dates if date.startswith(f"{map_year}-")]
        available_months = sorted({date[5:7] for date in year_dates})
        map_month = st.selectbox(
            "Month",
            available_months,
            index=len(available_months) - 1,
            format_func=lambda month: pd.Timestamp(f"{map_year}-{month}-01").strftime(
                "%B"
            ),
            key="cams_map_month",
        )
        month_dates = [
            date for date in year_dates if date.startswith(f"{map_year}-{map_month}-")
        ]
        map_date = st.selectbox(
            "Day",
            month_dates,
            index=len(month_dates) - 1,
            format_func=lambda date: pd.to_datetime(date).strftime("%d %B %Y"),
            key="cams_map_date",
        )
        reset_filters_button(
            {
                "cams_map_year": available_years[-1],
                "cams_map_month": available_months[-1],
                "cams_map_date": month_dates[-1],
            },
            key="reset_cams_map_filters",
        )
    st.caption(
        f"Map source: {map_data_mode} | Selected date: {map_date} | "
        f"Shared 8-hour period: {selected_period}"
    )
    provenance_banner(
        "VALIDATED MAP · JAN 2024 GOLD"
        if map_data_mode.startswith("Validated")
        else "EXTENDED CAMS EAC4 MAP · 2024–2025",
        "validated" if map_data_mode.startswith("Validated") else "model",
    )
    if map_data_mode == "Extended 2024–2025 map":
        map_rows = map_hourly[map_hourly["local_date"] == str(map_date)].copy()
    else:
        map_rows = map_hourly[
            map_hourly["local_date"].astype(str) == str(map_date)
        ].copy()
    if selected_period_code is not None:
        map_rows = map_rows[
            map_rows["local_period_code"].astype(str) == selected_period_code
        ]

    map_rows["governorate_code"] = map_rows["governorate_code"].astype(str).str.zfill(2)
    for col in [
        "pm25_ug_m3",
        "spatial_coverage_percent",
        "effective_grid_cells",
        "matched_grid_cells",
    ]:
        if col in map_rows.columns:
            map_rows[col] = pd.to_numeric(map_rows[col], errors="coerce")
    agg_spec = {
        "pm25_ug_m3": ("pm25_ug_m3", "mean"),
        "observations": ("pm25_ug_m3", "count"),
    }
    if "spatial_coverage_percent" in map_rows.columns:
        agg_spec["coverage_pct"] = ("spatial_coverage_percent", "mean")
    if "effective_grid_cells" in map_rows.columns:
        agg_spec["effective_cells"] = ("effective_grid_cells", "mean")
    if "matched_grid_cells" in map_rows.columns:
        agg_spec["matched_cells"] = ("matched_grid_cells", "mean")
    map_summary = map_rows.groupby("governorate_code", as_index=False).agg(**agg_spec)
    expected_obs = (
        int(map_rows["valid_time_utc"].nunique())
        if "valid_time_utc" in map_rows.columns
        else int(map_summary["observations"].max())
        if not map_summary.empty
        else 0
    )

    geo_path = Path(
        os.getenv(
            "EAQI_CAPMAS_GEOJSON_PATH",
            "/opt/eaqi-analytics/capmas_governorates_2017_validated.geojson",
        )
    )
    if not geo_path.is_file():
        st.error(
            "The validated CAPMAS governorate-boundary file is unavailable in the Streamlit analytics volume."
        )
    else:
        geo = json.loads(geo_path.read_text(encoding="utf-8"))
        values = map_summary["pm25_ug_m3"].dropna()
        if values.empty:
            st.info("No valid PM2.5 values are available for the selected period.")
        else:
            # Fixed scale keeps colors comparable across selected dates and periods.
            vmin, vmax = 0.0, 250.0

            def pm25_color(value):
                if value is None or pd.isna(value):
                    return [185, 190, 198, 150]
                # Continuous green -> yellow -> orange -> red -> purple ramp.
                stops = [
                    (0.0, (35, 139, 69)),
                    (0.25, (173, 221, 142)),
                    (0.50, (255, 230, 90)),
                    (0.75, (244, 109, 67)),
                    (1.0, (150, 40, 120)),
                ]
                t = (
                    0.5
                    if vmax <= vmin
                    else max(0.0, min(1.0, (float(value) - vmin) / (vmax - vmin)))
                )
                for idx in range(len(stops) - 1):
                    if stops[idx][0] <= t <= stops[idx + 1][0]:
                        t0, c0 = stops[idx]
                        t1, c1 = stops[idx + 1]
                        f = (t - t0) / (t1 - t0)
                        return [int(c0[j] + (c1[j] - c0[j]) * f) for j in range(3)] + [
                            190
                        ]
                return [150, 40, 120, 190]

            map_lookup = {
                str(row["governorate_code"]): row for _, row in map_summary.iterrows()
            }
            geo_codes = set()
            for feature in geo.get("features", []):
                props = feature.setdefault("properties", {})
                props["governorate_name_en"] = str(
                    props.get("governorate_name_en", "")
                ).strip()
                code = str(props.get("governorate_code", "")).strip().zfill(2)
                geo_codes.add(code)
                record = map_lookup.get(code)
                if record is None:
                    props.update(
                        {
                            "pm25_value": "No data",
                            "coverage_pct": "—",
                            "effective_cells": "—",
                            "matched_cells": "—",
                            "observations": 0,
                            "quality_status": "NO_DATA",
                            "fill_rgb": [185, 190, 198, 150],
                        }
                    )
                else:
                    val = record.get("pm25_ug_m3")
                    observed_obs = int(record.get("observations", 0))
                    props.update(
                        {
                            "pm25_value": round(float(val), 2)
                            if pd.notna(val)
                            else "No data",
                            "coverage_pct": round(
                                float(record.get("coverage_pct", float("nan"))), 1
                            )
                            if pd.notna(record.get("coverage_pct", float("nan")))
                            else "—",
                            "effective_cells": round(
                                float(record.get("effective_cells", float("nan"))), 2
                            )
                            if pd.notna(record.get("effective_cells", float("nan")))
                            else "—",
                            "matched_cells": round(
                                float(record.get("matched_cells", float("nan"))), 1
                            )
                            if pd.notna(record.get("matched_cells", float("nan")))
                            else "—",
                            "observations": observed_obs,
                            "expected_observations": expected_obs,
                            "quality_status": (
                                "NO_DATA"
                                if observed_obs == 0 or pd.isna(val)
                                else "COMPLETE"
                                if observed_obs == expected_obs
                                else "PARTIAL"
                            ),
                            "fill_rgb": pm25_color(val),
                        }
                    )

            missing_codes = sorted(set(map_lookup) - geo_codes)
            if missing_codes:
                st.error(
                    f"Could not match the following governorate codes to CAPMAS boundaries: {missing_codes}"
                )
            else:
                complete_count = int(
                    (
                        (map_summary["observations"] == expected_obs)
                        & map_summary["pm25_ug_m3"].notna()
                    ).sum()
                )
                with map_right:
                    st.metric(
                        "Governorates with Data",
                        f"{map_summary['governorate_code'].nunique()} / 27",
                    )
                    st.metric(
                        "Temporally Complete Governorates", f"{complete_count} / 27"
                    )
                # Streamlit's DeckGlJsonChart does not consistently parse
                # pydeck's @@=property accessors. Group features by computed
                # color and use literal RGBA values, avoiding JS expressions.
                features_by_color = {}
                for feature in geo.get("features", []):
                    rgba = tuple(
                        feature.get("properties", {}).get(
                            "fill_rgb", [185, 190, 198, 150]
                        )
                    )
                    features_by_color.setdefault(rgba, []).append(feature)

                layers = []
                for layer_index, (rgba, features) in enumerate(
                    features_by_color.items()
                ):
                    feature_collection = {
                        "type": "FeatureCollection",
                        "features": features,
                    }
                    layers.append(
                        pdk.Layer(
                            "GeoJsonLayer",
                            id=f"cams-governorates-{layer_index}",
                            data=feature_collection,
                            pickable=True,
                            stroked=True,
                            filled=True,
                            extruded=False,
                            get_fill_color=list(rgba),
                            get_line_color=[65, 75, 85, 210],
                            line_width_min_pixels=1,
                            auto_highlight=True,
                        )
                    )
                deck = pdk.Deck(
                    layers=layers,
                    initial_view_state=pdk.ViewState(
                        latitude=26.8, longitude=29.8, zoom=4.4, pitch=0, bearing=0
                    ),
                    map_style=None,
                    tooltip={
                        "html": (
                            "<b>{governorate_name_en}</b><br/>"
                            "PM2.5: {pm25_value} µg/m³<br/>"
                            "Spatial coverage: {coverage_pct}%<br/>"
                            "Effective grid cells: {effective_cells}<br/>"
                            "Matched grid cells: {matched_cells}<br/>"
                            "Observations: {observations}<br/>"
                            "Temporal status: {quality_status}"
                        ),
                        "style": {"backgroundColor": "white", "color": "#202124"},
                    },
                )
                st.pydeck_chart(deck, width="stretch", height=133)
                st.caption(
                    f"Fixed color scale: {vmin:.0f}–{vmax:.0f} µg/m³ across dates and periods; "
                    f"values above {vmax:.0f} use the highest color. Gray indicates no valid value."
                )
                st.caption(
                    "Spatial coverage describes the original CAMS EAC4 grid support (0.75°) after area-weighted aggregation; "
                    "it does not represent street-level resolution or ground measurements."
                )

st.divider()
st.subheader(
    f"Governorate Deep Dive — {labels.get(str(selected_code), str(selected_code))}"
)
selected_hourly = hourly[
    hourly["governorate_code"].astype(str) == str(selected_code)
].copy()
selected_daily = daily[
    daily["governorate_code"].astype(str) == str(selected_code)
].copy()
selected_monthly = monthly[monthly[gov_code] == str(selected_code)].copy()

if selected_period_code is not None and "local_period_code" in selected_hourly.columns:
    selected_hourly = selected_hourly[
        selected_hourly["local_period_code"].astype(str) == selected_period_code
    ]

h1, h2, h3 = st.columns(3)
if not selected_hourly.empty:
    h1.metric(
        "Mean PM2.5 — 3-hourly", f"{selected_hourly[hourly_value].mean():.2f} µg/m³"
    )
    h1.metric(
        "Maximum 3-hourly Value", f"{selected_hourly[hourly_value].max():.2f} µg/m³"
    )
if not selected_daily.empty:
    h2.metric("Daily Mean PM2.5", f"{selected_daily[daily_value].mean():.2f} µg/m³")
if not selected_monthly.empty:
    h3.metric("Monthly Mean", f"{selected_monthly.iloc[0][monthly_value]:.2f} µg/m³")

spatial_coverage_col = first_column(
    selected_hourly, ["spatial_coverage_percent", "spatial_coverage_ratio"]
)
effective_cells_col = first_column(selected_hourly, ["effective_grid_cells"])
if not selected_hourly.empty and (spatial_coverage_col or effective_cells_col):
    q1, q2 = st.columns(2)
    if spatial_coverage_col:
        coverage_value = selected_hourly[spatial_coverage_col].mean()
        if spatial_coverage_col.endswith("_ratio"):
            coverage_value *= 100
        q1.metric("Mean Spatial Coverage", f"{coverage_value:.2f}%")
    if effective_cells_col:
        q2.metric(
            "Mean Effective Grid Cells",
            f"{selected_hourly[effective_cells_col].mean():.2f}",
        )

if hourly_time and not selected_hourly.empty:
    selected_hourly[hourly_time] = pd.to_datetime(
        selected_hourly[hourly_time], errors="coerce"
    )
    selected_hourly = selected_hourly.dropna(subset=[hourly_time]).sort_values(
        hourly_time
    )
    st.markdown("**Three-hourly Time Series**")
    _hourly_fig = px.line(
        selected_hourly,
        x=hourly_time,
        y=hourly_value,
        labels={hourly_time: "Cairo local time", hourly_value: "PM2.5 (µg/m³)"},
    )
    _hourly_fig.update_layout(height=300, template="plotly_white")
    _hourly_fig.update_traces(
        line={"color": "#087f8c", "width": 2},
        hovertemplate="%{x}<br>%{y:.2f} µg/m³<extra></extra>",
    )
    st.plotly_chart(_hourly_fig, width="stretch")
    csv_download(
        selected_hourly,
        label="Download Three-Hourly Series (CSV)",
        file_name="EAQI_cams_eac4_three_hourly.csv",
    )
else:
    st.info(
        "The local-time field is unavailable in Hourly Gold; inspect the table to review available fields."
    )

if daily_date and not selected_daily.empty:
    selected_daily[daily_date] = pd.to_datetime(
        selected_daily[daily_date], errors="coerce"
    )
    selected_daily = selected_daily.dropna(subset=[daily_date]).sort_values(daily_date)
    st.markdown("**Daily Mean**")
    _daily_fig = px.line(
        selected_daily,
        x=daily_date,
        y=daily_value,
        labels={
            daily_date: "Cairo local date",
            daily_value: "Daily mean PM2.5 (µg/m³)",
        },
    )
    _daily_fig.update_layout(height=260, template="plotly_white")
    _daily_fig.update_traces(
        line={"color": "#087f8c", "width": 3},
        hovertemplate="%{x|%d %b %Y}<br>%{y:.2f} µg/m³<extra></extra>",
    )
    st.plotly_chart(_daily_fig, width="stretch")
    csv_download(
        selected_daily,
        label="Download Daily CAMS EAC4 Series (CSV)",
        file_name="EAQI_cams_eac4_daily.csv",
    )
    daily_quality_fields = [
        daily_date,
        daily_value,
        "observed_3hourly_instants",
        "temporal_coverage_percent",
        "mean_spatial_coverage_ratio",
        "mean_effective_grid_cells",
        "daily_quality_status",
    ]
    daily_quality_fields = [
        c for c in daily_quality_fields if c in selected_daily.columns
    ]
    if len(daily_quality_fields) > 2:
        st.markdown("**Daily Record Completeness & Quality**")
        st.dataframe(
            selected_daily[daily_quality_fields], width="stretch", hide_index=True
        )

st.divider()
st.subheader("Governorate Comparison — Monthly Gold")
monthly_detail_columns = [
    gov_code,
    gov_name,
    monthly_value,
    "monthly_min_daily_pm25_ug_m3",
    "monthly_max_daily_pm25_ug_m3",
    "observed_days",
    "complete_days",
    "expected_days",
    "monthly_temporal_coverage_ratio",
    "monthly_quality_status",
]
monthly_detail_columns = [c for c in monthly_detail_columns if c in monthly.columns]
monthly_display = monthly[monthly_detail_columns].copy()
if "monthly_temporal_coverage_ratio" in monthly_display.columns:
    monthly_display["monthly_temporal_coverage_ratio"] *= 100
monthly_display = monthly_display.sort_values(monthly_value, ascending=False)
monthly_display = monthly_display.rename(
    columns={
        gov_code: "Governorate Code",
        gov_name: "Governorate",
        monthly_value: "Monthly Mean PM2.5 (µg/m³)",
        "monthly_min_daily_pm25_ug_m3": "Monthly Min (µg/m³)",
        "monthly_max_daily_pm25_ug_m3": "Monthly Max (µg/m³)",
        "observed_days": "Observed Days",
        "complete_days": "Complete Days",
        "expected_days": "Expected Days",
        "monthly_temporal_coverage_ratio": "Monthly Temporal Coverage (%)",
        "monthly_quality_status": "Quality Status",
    }
)
rank_plot = monthly_display.sort_values("Monthly Mean PM2.5 (µg/m³)", ascending=True)
fig = px.bar(
    rank_plot,
    x="Monthly Mean PM2.5 (µg/m³)",
    y="Governorate",
    orientation="h",
    color="Monthly Mean PM2.5 (µg/m³)",
    color_continuous_scale=["#48b6c4", "#087f8c", "#d49a32", "#d66a45"],
)
fig.update_layout(
    height=760, template="plotly_white", margin={"l": 120, "r": 25, "t": 35, "b": 55}
)
fig.update_traces(hovertemplate="<b>%{y}</b><br>%{x:.2f} µg/m³<extra></extra>")
st.plotly_chart(fig, width="stretch")
st.dataframe(monthly_display, width="stretch", hide_index=True)
csv_download(
    monthly_display,
    label="Download Monthly CAMS EAC4 Ranking (CSV)",
    file_name="EAQI_cams_eac4_monthly_ranking.csv",
)

coverage_columns = [
    c
    for c in monthly.columns
    if "coverage" in c.lower() or "effective_grid_cells" in c.lower()
]
quality_columns = [
    c
    for c in monthly.columns
    if c in {"quality_status", "monthly_quality_status", "data_classification"}
]
if coverage_columns or quality_columns:
    st.subheader("Data Quality & Coverage")
    cols = [gov_code, gov_name] + coverage_columns + quality_columns
    st.dataframe(monthly[cols], width="stretch", hide_index=True)

with st.expander("Source Details & Methodology"):
    st.json(
        {
            "source": source,
            "counts": payload.get("counts"),
            "independent_monthly_verification": payload.get(
                "independent_monthly_verification"
            ),
            "native_resolution_degrees": source.get("native_resolution_degrees"),
            "spatial_method": source.get("spatial_method"),
            "geography_source": source.get("geography_source"),
            "classification": source.get("classification"),
        }
    )
    st.markdown(
        """
- Unit conversion from kg m⁻³ to µg/m³ is performed in the Silver layer.
- Spatial aggregation is area-weighted using CAPMAS governorate boundaries in EPSG:6933.
- Local reporting time is Africa/Cairo; source timestamps are retained in UTC.
- Zero values are preserved and are not removed automatically.
- Values are not US AQI and must not be interpreted as official health categories.
- CAMS EAC4 is a historical reanalysis, not ground-truth validation data or a future forecast.
        """
    )


st.divider()
st.header("Exploratory Data Analysis (EDA)")
st.caption(
    "The following analyses are computed from the validated CAMS EAC4 Gold snapshot. Missing values are not imputed and outliers are not removed automatically."
)

eda_hourly = hourly.copy()
eda_daily = daily.copy()
eda_monthly = monthly.copy()
for _frame, _cols in [
    (
        eda_hourly,
        [
            "pm25_ug_m3",
            "effective_grid_cells",
            "spatial_coverage_percent",
            "valid_cell_count",
            "local_hour",
        ],
    ),
    (
        eda_daily,
        [
            "daily_mean_pm25_ug_m3",
            "temporal_coverage_percent",
            "mean_spatial_coverage_ratio",
            "mean_effective_grid_cells",
        ],
    ),
    (eda_monthly, ["monthly_mean_daily_pm25_ug_m3", "monthly_temporal_coverage_ratio"]),
]:
    for _col in _cols:
        if _col in _frame.columns:
            _frame[_col] = pd.to_numeric(_frame[_col], errors="coerce")

eda_tabs = st.tabs(
    [
        "Descriptive Statistics",
        "Temporal Analysis",
        "Spatial Analysis",
        "Quality & Outliers",
        "Correlations & Features",
    ]
)

with eda_tabs[0]:
    st.subheader("PM2.5 Descriptive Statistics")
    _pm25_values = pd.to_numeric(eda_hourly["pm25_ug_m3"], errors="coerce").dropna()
    if _pm25_values.empty:
        st.info("No valid PM2.5 observations are available for descriptive statistics.")
    else:
        _desc = (
            _pm25_values.describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95])
            .rename_axis("Statistic")
            .reset_index(name="PM2.5 (µg/m³)")
        )
        _desc["PM2.5 (µg/m³)"] = [
            f"{value:,.0f}" if statistic == "count" else f"{value:,.3f}"
            for statistic, value in zip(
                _desc["Statistic"], _desc["PM2.5 (µg/m³)"], strict=True
            )
        ]
        # Use a plain two-column table so the statistic labels and numeric values
        # are explicit instead of relying on an implicit pandas index.
        st.table(_desc)
    _hist = _pm25_values
    st.markdown("**PM2.5 Concentration Distribution — 30 Bins**")
    if _hist.empty:
        st.info(
            "No valid PM2.5 values are available for the concentration distribution."
        )
    else:
        _hist_bins = pd.cut(_hist, bins=30).value_counts().sort_index()
        # Keep the interval index under an explicit column name. reset_index()
        # otherwise inherits the Series name (pm25_ug_m3), so Plotly cannot find
        # the requested "Concentration bin" x-axis field.
        _hist_plot = _hist_bins.rename_axis("Concentration bin").reset_index(
            name="Frequency"
        )
        _hist_plot["Concentration bin"] = _hist_plot["Concentration bin"].astype(str)
        _hist_fig = px.bar(
            _hist_plot,
            x="Concentration bin",
            y="Frequency",
            labels={"Concentration bin": "PM2.5 bin", "Frequency": "Frequency"},
        )
        _hist_fig.update_layout(
            height=280, template="plotly_white", xaxis={"tickangle": -45}
        )
        st.plotly_chart(_hist_fig, width="stretch")
        csv_download(
            _hist_plot,
            label="Download PM2.5 Distribution (CSV)",
            file_name="EAQI_cams_eac4_pm25_distribution.csv",
        )
    st.caption(
        "These statistics describe January 2024 only; they do not represent annual or seasonal distributions."
    )

with eda_tabs[1]:
    st.subheader("Temporal Patterns")
    _time_profile = (
        eda_hourly.groupby("local_hour", as_index=False)
        .agg(mean_pm25=("pm25_ug_m3", "mean"), median_pm25=("pm25_ug_m3", "median"))
        .sort_values("local_hour")
    )
    st.markdown("**Mean PM2.5 by Cairo Local Hour**")
    _time_fig = px.line(
        _time_profile,
        x="local_hour",
        y=["mean_pm25", "median_pm25"],
        labels={
            "local_hour": "Cairo local hour",
            "value": "PM2.5 (µg/m³)",
            "variable": "Statistic",
        },
    )
    _time_fig.update_layout(height=280, template="plotly_white")
    st.plotly_chart(_time_fig, width="stretch")
    _daily_profile = (
        eda_daily.groupby("local_date", as_index=False)
        .agg(
            mean_pm25=(daily_value, "mean"),
            complete_governorates=(
                "daily_quality_status",
                lambda x: int((x == "COMPLETE").sum()),
            ),
        )
        .sort_values("local_date")
    )
    _daily_profile["local_date"] = pd.to_datetime(
        _daily_profile["local_date"], errors="coerce"
    )
    st.markdown("**Daily Trend in the Governorate Mean**")
    _daily_profile_fig = px.line(
        _daily_profile,
        x="local_date",
        y="mean_pm25",
        labels={
            "local_date": "Cairo local date",
            "mean_pm25": "Daily mean PM2.5 (µg/m³)",
        },
    )
    _daily_profile_fig.update_layout(height=280, template="plotly_white")
    st.plotly_chart(_daily_profile_fig, width="stretch")
    csv_download(
        _daily_profile,
        label="Download Daily Temporal Profile (CSV)",
        file_name="EAQI_cams_eac4_daily_profile.csv",
    )
    st.markdown("**Daily Governorate Completeness**")
    _completeness_fig = px.area(
        _daily_profile,
        x="local_date",
        y="complete_governorates",
        labels={
            "local_date": "Cairo local date",
            "complete_governorates": "Complete governorates",
        },
    )
    _completeness_fig.update_layout(height=180, template="plotly_white")
    st.plotly_chart(_completeness_fig, width="stretch")
    if "local_period_code" in eda_hourly.columns:
        _period = eda_hourly.groupby("local_period_label", as_index=False).agg(
            mean_pm25=("pm25_ug_m3", "mean")
        )
        st.markdown("**Comparison of Local Eight-hour Periods**")
        _period_fig = px.bar(
            _period,
            x="local_period_label",
            y="mean_pm25",
            labels={
                "local_period_label": "Local period",
                "mean_pm25": "Mean PM2.5 (µg/m³)",
            },
        )
        _period_fig.update_layout(height=220, template="plotly_white")
        st.plotly_chart(_period_fig, width="stretch")
        csv_download(
            _period,
            label="Download Period Comparison (CSV)",
            file_name="EAQI_cams_eac4_period_comparison.csv",
        )

with eda_tabs[2]:
    st.subheader("Spatial Differences Across Governorates")
    _gov_profile = (
        eda_hourly.groupby(["governorate_code", "governorate_name"], as_index=False)
        .agg(
            mean_pm25=("pm25_ug_m3", "mean"),
            median_pm25=("pm25_ug_m3", "median"),
            std_pm25=("pm25_ug_m3", "std"),
            min_pm25=("pm25_ug_m3", "min"),
            max_pm25=("pm25_ug_m3", "max"),
            observations=("pm25_ug_m3", "count"),
        )
        .sort_values("mean_pm25", ascending=False)
    )
    _gov_fig = px.bar(
        _gov_profile.sort_values("mean_pm25", ascending=True),
        x="mean_pm25",
        y="governorate_name",
        orientation="h",
        labels={"mean_pm25": "Mean PM2.5 (µg/m³)", "governorate_name": "Governorate"},
    )
    _gov_fig.update_layout(
        height=650,
        template="plotly_white",
        margin={"l": 120, "r": 25, "t": 35, "b": 55},
    )
    st.plotly_chart(_gov_fig, width="stretch")
    st.dataframe(_gov_profile, width="stretch", hide_index=True)
    csv_download(
        _gov_profile,
        label="Download Governorate PM2.5 Profile (CSV)",
        file_name="EAQI_cams_eac4_governorate_profile.csv",
    )
    st.caption(
        "Governorate ranking is based on area-weighted CAMS EAC4 estimates, not ground-station observations."
    )

with eda_tabs[3]:
    st.subheader("Quality Audit & Outlier Review")
    _pm = pd.to_numeric(eda_hourly["pm25_ug_m3"], errors="coerce")
    _grouped_pm = eda_hourly.assign(_pm25_numeric=_pm).groupby("governorate_code")[
        "_pm25_numeric"
    ]
    _q1 = _grouped_pm.transform(lambda values: values.quantile(0.25))
    _q3 = _grouped_pm.transform(lambda values: values.quantile(0.75))
    _iqr = _q3 - _q1
    _iqr_lower = _q1 - 1.5 * _iqr
    _iqr_upper = _q3 + 1.5 * _iqr
    _iqr_flags = ((_pm < _iqr_lower) | (_pm > _iqr_upper)).fillna(False)

    _missing_pm25 = int(_pm.isna().sum())
    _duplicate_keys = int(
        eda_hourly.duplicated(["valid_time_utc", "governorate_code"]).sum()
    )
    _negative_pm25 = int((_pm < 0).sum())
    _coverage_mean = (
        pd.to_numeric(eda_hourly["spatial_coverage_percent"], errors="coerce").mean()
        if "spatial_coverage_percent" in eda_hourly
        else float("nan")
    )
    _grid_cells_mean = (
        pd.to_numeric(eda_hourly["effective_grid_cells"], errors="coerce").mean()
        if "effective_grid_cells" in eda_hourly
        else float("nan")
    )
    _qa1, _qa2, _qa3 = st.columns(3)
    _qa1.metric("Missing PM2.5", f"{_missing_pm25:,}")
    _qa2.metric("Duplicate time/governorate keys", f"{_duplicate_keys:,}")
    _qa3.metric("Governorate-level IQR flags", f"{int(_iqr_flags.sum()):,}")

    _qa_summary = pd.DataFrame(
        [
            {
                "Audit check": "Negative PM2.5 observations",
                "Result": f"{_negative_pm25:,}",
            },
            {
                "Audit check": "Minimum PM2.5 (µg/m³)",
                "Result": f"{_pm.min():,.3f}" if _pm.notna().any() else "—",
            },
            {
                "Audit check": "Maximum PM2.5 (µg/m³)",
                "Result": f"{_pm.max():,.3f}" if _pm.notna().any() else "—",
            },
            {
                "Audit check": "Mean spatial coverage (%)",
                "Result": f"{_coverage_mean:,.2f}" if pd.notna(_coverage_mean) else "—",
            },
            {
                "Audit check": "Mean effective grid cells",
                "Result": f"{_grid_cells_mean:,.3f}"
                if pd.notna(_grid_cells_mean)
                else "—",
            },
        ]
    )
    st.table(_qa_summary)

    _out_details = eda_hourly.assign(
        _iqr_lower_bound=_iqr_lower,
        _iqr_upper_bound=_iqr_upper,
    )
    _out_columns = [
        column
        for column in [
            "valid_time_cairo",
            "governorate_name",
            "pm25_ug_m3",
            "_iqr_lower_bound",
            "_iqr_upper_bound",
            "spatial_coverage_percent",
            "effective_grid_cells",
        ]
        if column in _out_details.columns
    ]
    _out_view = (
        _out_details.loc[_iqr_flags, _out_columns]
        .sort_values("pm25_ug_m3", ascending=False)
        .rename(
            columns={
                "valid_time_cairo": "Cairo local time",
                "governorate_name": "Governorate",
                "pm25_ug_m3": "PM2.5 (µg/m³)",
                "_iqr_lower_bound": "Governorate IQR lower bound",
                "_iqr_upper_bound": "Governorate IQR upper bound",
                "spatial_coverage_percent": "Spatial coverage (%)",
                "effective_grid_cells": "Effective grid cells",
            }
        )
    )
    st.markdown("**Governorate-level IQR Flags for Contextual Review**")
    if _out_view.empty:
        st.info("No governorate-level IQR outliers were identified in this snapshot.")
    else:
        st.dataframe(_out_view, width="stretch", hide_index=True)
    st.caption(
        "IQR limits are calculated separately for each governorate. Flags are statistical review candidates, not automatic data errors, and no observations are removed."
    )

with eda_tabs[4]:
    st.subheader("Correlation Analysis & Available Features")
    _corr_cols = [
        c
        for c in [
            "pm25_ug_m3",
            "effective_grid_cells",
            "spatial_coverage_percent",
            "valid_cell_count",
        ]
        if c in eda_hourly.columns
    ]
    _pearson = eda_hourly[_corr_cols].corr(method="pearson")
    _spearman = eda_hourly[_corr_cols].corr(method="spearman")
    st.markdown("**Pearson correlation**")
    st.dataframe(_pearson.round(3), width="stretch")
    st.markdown("**Spearman correlation**")
    st.dataframe(_spearman.round(3), width="stretch")
    st.info(
        "The current snapshot does not contain temperature, humidity, wind, or other meteorological variables. "
        "These correlations therefore cover PM2.5 and spatial/quality-support variables only; they are not a meteorological analysis and do not establish causality."
    )
    st.markdown("**Feature Availability Assessment**")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "field": "PM2.5",
                    "role": "Reanalysis target/context",
                    "status": "Available",
                },
                {
                    "field": "local_hour / local_date",
                    "role": "Temporal context",
                    "status": "Available",
                },
                {
                    "field": "governorate_code",
                    "role": "Spatial identifier",
                    "status": "Available",
                },
                {
                    "field": "effective_grid_cells / coverage",
                    "role": "Quality metadata; use as predictors only with justification",
                    "status": "Available",
                },
                {
                    "field": "Temperature / Humidity / Wind",
                    "role": "Meteorological predictors",
                    "status": "Not present in this snapshot",
                },
            ]
        ),
        width="stretch",
        hide_index=True,
    )

st.divider()
st.subheader("Analytics & ML Readiness Assessment")
_ready_cols = st.columns(3)
_ready_cols[0].metric(
    "3-hourly Key Coverage",
    f"{len(hourly.drop_duplicates(['valid_time_utc', 'governorate_code'])) / (31 * 8 * 27) * 100:.1f}%",
)
_ready_cols[1].metric(
    "Complete Daily Records",
    f"{int((daily['daily_quality_status'] == 'COMPLETE').sum())} / {len(daily)}",
)
_ready_cols[2].metric(
    "Complete Monthly Governorates",
    f"{int((monthly['monthly_quality_status'] == 'COMPLETE').sum())} / {len(monthly)}",
)
st.info(
    "Exploratory analytics for this snapshot are complete. However, ML readiness remains PARTIAL: "
    "the period covers one month only, this source has no meteorological predictors, and CAMS EAC4 is a reanalysis rather than independent ground truth. "
    "Forecast data must be qualified and joined without temporal leakage before production training."
)
source_footer(
    "CAMS EAC4 atmospheric reanalysis + Delta Gold verified snapshot",
    limitation="Modeled reanalysis, not ground-station observations or regulatory measurements.",
)
