from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px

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


st.set_page_config(
    page_title="Multi-Source Air Quality Analytics | EAQI",
    page_icon="🌍",
    layout="wide",
)
apply_branding()
page_header(
    "Cross-Source Analytics",
    "Explore exact joins and correlations across OpenAQ, weather reanalysis, CAMS EAC4, and CAMS Global.",
    section="EXPLORATORY ANALYTICS",
    badge="Artifacts · Correlation Only",
    badge_type="model",
)
provenance_banner(
    "MIXED-SOURCE ANALYTICS · OBSERVATIONS AND MODELS HAVE DIFFERENT SPATIAL SUPPORT",
    "model",
)

ROOT = Path(
    os.getenv(
        "EAQI_CROSS_SOURCE_ANALYTICS_DIR",
        "/opt/eaqi-analytics/cross_source_analysis",
    )
)
ARTIFACT_FILENAMES = {
    "kpi": "cross_source_kpis.json",
    "weather_join": "openaq_weather_exact_timestamp_join.csv",
    "weather_corr": "openaq_weather_correlations.csv",
    "cams_join": "openaq_cams_eac4_exact_timestamp_join.csv",
    "cams_global": "cams_global_monthly_profile.csv",
}
REQUIRED_COLUMNS = {
    "weather_join": {
        "timestamp",
        "pm25_ug_m3",
        "temperature_2m",
        "dew_point_2m",
        "relative_humidity_2m",
        "cloud_cover",
        "wind_speed_10m",
    },
    "weather_corr": {"weather_variable", "pearson_r", "spearman_rho"},
    "cams_join": {"valid_time_utc", "openaq_pm25_ug_m3", "pm25_ug_m3"},
    "cams_global": {"month_start_date", "name_en", "average_value"},
}


@st.cache_data(
    ttl=600, max_entries=1, show_spinner="Loading cross-source analytics artifacts..."
)
def _load_artifacts(
    root_text: str, artifact_signature: tuple[tuple[str, int, int], ...]
):
    del artifact_signature  # Included in the cache key to invalidate changed files.
    root = Path(root_text)
    artifact_paths = {
        name: root / filename for name, filename in ARTIFACT_FILENAMES.items()
    }
    missing_files = [
        str(path) for path in artifact_paths.values() if not path.is_file()
    ]
    if missing_files:
        raise FileNotFoundError(
            "Missing cross-source artifacts: " + ", ".join(missing_files)
        )

    payload = json.loads(artifact_paths["kpi"].read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("cross_source_kpis.json must contain a JSON object.")

    tables = {
        name: pd.read_csv(artifact_paths[name])
        for name in ("weather_join", "weather_corr", "cams_join", "cams_global")
    }
    for name, required in REQUIRED_COLUMNS.items():
        missing_columns = sorted(required - set(tables[name].columns))
        if missing_columns:
            raise ValueError(
                f"{name} artifact is missing required columns: {missing_columns}"
            )
    return payload, tables


def _metric(value, decimals: int = 0, suffix: str = "") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if pd.isna(number):
        return "—"
    return f"{number:,.{decimals}f}{suffix}"


artifact_signature = tuple(
    (
        filename,
        (ROOT / filename).stat().st_size if (ROOT / filename).is_file() else -1,
        (ROOT / filename).stat().st_mtime_ns if (ROOT / filename).is_file() else -1,
    )
    for filename in ARTIFACT_FILENAMES.values()
)

try:
    kpi, tables = _load_artifacts(str(ROOT), artifact_signature)
    # st.cache_data returns isolated dataframe copies; additional .copy() calls
    # here would double transient memory use on every widget rerun.
    weather_join = tables["weather_join"]
    weather_corr = tables["weather_corr"]
    cams_join = tables["cams_join"]
    cams_global = tables["cams_global"]
    if "name_en" in cams_global.columns:
        cams_global["name_en"] = cams_global["name_en"].astype("string").str.strip()
except (FileNotFoundError, json.JSONDecodeError, OSError, ValueError) as exc:
    st.error("Cross-source analytics artifacts are unavailable or invalid.")
    st.info(
        "Set the artifact path using EAQI_CROSS_SOURCE_ANALYTICS_DIR, "
        "then run scripts/run_cross_source_analytics.py to generate the artifacts."
    )
    safe_technical_details("Technical details", exc)
    st.stop()

st.info(
    "This page presents exploratory analysis from existing local artifacts. "
    "No new API extraction is performed by this page."
)
top_metadata(
    refresh="Published local analytics artifacts",
    timezone="UTC / Africa/Cairo",
    coverage="Exact-timestamp joins and monthly profiles",
    data_type="Mixed observations + modeled sources",
)

w = kpi.get("weather_reanalysis")
w = w if isinstance(w, dict) else {}
c = kpi.get("cams_eac4_vs_openaq")
c = c if isinstance(c, dict) else {}
g = kpi.get("cams_global_monthly")
g = g if isinstance(g, dict) else {}

a, b, d, e = st.columns(4)
a.metric("OpenAQ ↔ Weather exact pairs", _metric(w.get("exact_timestamp_pairs")))
b.metric(
    "Weather / station distance",
    _metric(w.get("station_to_weather_grid_distance_km"), 1, " km"),
)
d.metric("OpenAQ ↔ EAC4 exact pairs", _metric(c.get("n_exact_timestamp_pairs")))
e.metric("EAC4 / OpenAQ Pearson r", _metric(c.get("pearson_r"), 3))

tabs = st.tabs(
    [
        "Weather Relationships",
        "CAMS EAC4 vs OpenAQ",
        "CAMS Global",
        "Methodology & Limitations",
    ]
)

with tabs[0]:
    provenance_banner(
        "OpenAQ observations + weather model · exploratory relationship", "model"
    )
    st.subheader("PM2.5 vs meteorological variables")
    if weather_join.empty:
        st.info("The OpenAQ-to-weather join artifact exists but contains no rows.")
    else:
        weather_join["timestamp"] = pd.to_datetime(
            weather_join["timestamp"], utc=True, errors="coerce"
        )
        weather_join = weather_join.dropna(subset=["timestamp"])
        st.caption(
            f"Exact UTC matches: {len(weather_join):,}. "
            f"Matched period: {weather_join['timestamp'].min()} to "
            f"{weather_join['timestamp'].max()}."
        )
    if weather_corr.empty:
        st.info("No weather-correlation results are available to display.")
    else:
        weather_corr[["pearson_r", "spearman_rho"]] = weather_corr[
            ["pearson_r", "spearman_rho"]
        ].apply(pd.to_numeric, errors="coerce")
        st.dataframe(weather_corr.round(3), width="stretch", hide_index=True)
        corr_long = weather_corr.melt(
            id_vars="weather_variable",
            value_vars=["pearson_r", "spearman_rho"],
            var_name="Coefficient",
            value_name="Correlation",
        )
        corr_long["Coefficient"] = corr_long["Coefficient"].replace(
            {"pearson_r": "Pearson r", "spearman_rho": "Spearman rho"}
        )
        fig = px.bar(
            corr_long,
            x="weather_variable",
            y="Correlation",
            color="Coefficient",
            barmode="group",
            color_discrete_map={"Pearson r": "#087f8c", "Spearman rho": "#d49a32"},
        )
        fig.update_layout(height=340, template="plotly_white", yaxis_range=[-1, 1])
        st.plotly_chart(fig, width="stretch")

    if not weather_join.empty:
        for column in (
            "pm25_ug_m3",
            "temperature_2m",
            "dew_point_2m",
            "relative_humidity_2m",
            "cloud_cover",
            "wind_speed_10m",
        ):
            weather_join[column] = pd.to_numeric(weather_join[column], errors="coerce")
        st.markdown("**OpenAQ PM2.5 time series**")
        _pm_fig = px.line(
            weather_join,
            x="timestamp",
            y="pm25_ug_m3",
            labels={"timestamp": "UTC time", "pm25_ug_m3": "OpenAQ PM2.5 (µg/m³)"},
            markers=True,
        )
        _pm_fig.update_layout(height=240, template="plotly_white")
        st.plotly_chart(_pm_fig, width="stretch")
        csv_download(
            weather_join,
            label="Download OpenAQ–Weather Join (CSV)",
            file_name="EAQI_openaq_weather_join.csv",
        )
        # Build the multi-series charts in explicit long form. This avoids Plotly
        # Express wide-form inference edge cases when CSV columns contain nullable
        # numeric values or mixed pandas dtypes.
        st.markdown("**Temperature and dew point (°C)**")
        _temp_long = (
            weather_join[["timestamp", "temperature_2m", "dew_point_2m"]]
            .melt(
                id_vars="timestamp",
                var_name="Variable",
                value_name="Temperature (°C)",
            )
            .dropna(subset=["Temperature (°C)"])
        )
        if _temp_long.empty:
            st.info(
                "Temperature and dew-point values are unavailable in this weather join."
            )
        else:
            _temp_fig = px.line(
                _temp_long,
                x="timestamp",
                y="Temperature (°C)",
                color="Variable",
                markers=True,
            )
            _temp_fig.update_layout(
                height=300, template="plotly_white", xaxis_title="UTC time"
            )
            st.plotly_chart(_temp_fig, width="stretch")

        st.markdown("**Relative humidity and cloud cover (%)**")
        _humidity_long = (
            weather_join[["timestamp", "relative_humidity_2m", "cloud_cover"]]
            .melt(
                id_vars="timestamp",
                var_name="Variable",
                value_name="Percent (%)",
            )
            .dropna(subset=["Percent (%)"])
        )
        if _humidity_long.empty:
            st.info(
                "Relative-humidity and cloud-cover values are unavailable in this weather join."
            )
        else:
            _humidity_fig = px.line(
                _humidity_long,
                x="timestamp",
                y="Percent (%)",
                color="Variable",
                markers=True,
            )
            _humidity_fig.update_layout(
                height=300, template="plotly_white", xaxis_title="UTC time"
            )
            st.plotly_chart(_humidity_fig, width="stretch")
        st.markdown("**Wind speed (m/s)**")
        _wind_fig = px.line(
            weather_join,
            x="timestamp",
            y="wind_speed_10m",
            labels={"timestamp": "UTC time", "wind_speed_10m": "Wind speed (m/s)"},
            markers=True,
        )
        _wind_fig.update_layout(height=200, template="plotly_white")
        st.plotly_chart(_wind_fig, width="stretch")
        scatter_rows = weather_join.dropna(subset=["temperature_2m", "pm25_ug_m3"])
        if not scatter_rows.empty:
            st.markdown("**PM2.5 vs temperature**")
            _scatter_fig = px.scatter(
                scatter_rows,
                x="temperature_2m",
                y="pm25_ug_m3",
                labels={
                    "temperature_2m": "Temperature (°C)",
                    "pm25_ug_m3": "OpenAQ PM2.5 (µg/m³)",
                },
            )
            _scatter_fig.update_layout(height=300, template="plotly_white")
            _scatter_fig.update_traces(
                marker={"color": "#087f8c"},
                hovertemplate="Temperature %{x:.1f} °C<br>PM2.5 %{y:.2f} µg/m³<extra></extra>",
            )
            st.plotly_chart(_scatter_fig, width="stretch")
    st.info(
        "The station is "
        + _metric(w.get("station_to_weather_grid_distance_km"), 2, " km")
        + " from the weather grid point. These are regional exploratory relationships, not a "
        "co-located comparison, and they do not establish causality."
    )

with tabs[1]:
    provenance_banner(
        "OpenAQ observations + CAMS EAC4 reanalysis · correlation comparison", "model"
    )
    st.subheader("Cairo OpenAQ sensor vs governorate-area CAMS EAC4")
    if cams_join.empty:
        st.info("The CAMS EAC4-to-OpenAQ join artifact contains no rows.")
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Pearson r", _metric(c.get("pearson_r"), 3))
        m2.metric("Spearman rho", _metric(c.get("spearman_rho"), 3))
        m3.metric(
            "Mean bias CAMS − OpenAQ",
            _metric(c.get("mean_bias_cams_minus_openaq_ug_m3"), 1, " µg/m³"),
        )
        m4.metric("MAE", _metric(c.get("mae_ug_m3"), 1, " µg/m³"))
        cams_join["valid_time_utc"] = pd.to_datetime(
            cams_join["valid_time_utc"], errors="coerce", utc=True
        )
        for column in ("openaq_pm25_ug_m3", "pm25_ug_m3"):
            cams_join[column] = pd.to_numeric(cams_join[column], errors="coerce")
        cams_join = cams_join.dropna(
            subset=["valid_time_utc", "openaq_pm25_ug_m3", "pm25_ug_m3"]
        )
        if not cams_join.empty:
            _cams_line = px.line(
                cams_join,
                x="valid_time_utc",
                y=["openaq_pm25_ug_m3", "pm25_ug_m3"],
                labels={
                    "valid_time_utc": "UTC time",
                    "value": "PM2.5 (µg/m³)",
                    "variable": "Source",
                },
            )
            _cams_line.update_layout(height=360, template="plotly_white")
            st.plotly_chart(_cams_line, width="stretch")
            _cams_scatter = px.scatter(
                cams_join,
                x="openaq_pm25_ug_m3",
                y="pm25_ug_m3",
                labels={
                    "openaq_pm25_ug_m3": "OpenAQ PM2.5 (µg/m³)",
                    "pm25_ug_m3": "CAMS EAC4 PM2.5 (µg/m³)",
                },
            )
            _cams_scatter.update_layout(height=320, template="plotly_white")
            st.plotly_chart(_cams_scatter, width="stretch")
            st.dataframe(cams_join.head(100), width="stretch", hide_index=True)
            csv_download(
                cams_join.head(100),
                label="Download CAMS–OpenAQ Comparison (CSV)",
                file_name="EAQI_cams_openaq_comparison.csv",
            )
        else:
            st.info(
                "No valid numeric time pairs are available for the CAMS EAC4 charts."
            )
    st.info(
        "This comparison pairs one OpenAQ sensor with an area-weighted CAMS EAC4 governorate mean; "
        "their spatial supports differ, and a high bias means correlation alone cannot establish CAMS accuracy."
    )

with tabs[2]:
    provenance_banner("CAMS Global monthly series · separate from CAMS EAC4", "model")
    st.subheader("CAMS Global monthly coverage")
    st.write(
        {
            "Rows": g.get("rows", "—"),
            "Governorates": g.get("governorates", "—"),
            "Months": g.get("months", "—"),
            "Period": (f"{g.get('period_start', '—')} → {g.get('period_end', '—')}"),
            "100% temporal coverage": g.get("rows_temporal_coverage_100pct", "—"),
            "100% spatial coverage": g.get("rows_spatial_coverage_100pct", "—"),
        }
    )
    if cams_global.empty:
        st.info("The CAMS Global monthly artifact contains no rows.")
    else:
        cams_global["month_start_date"] = pd.to_datetime(
            cams_global["month_start_date"], errors="coerce"
        )
        options = sorted(cams_global["name_en"].dropna().astype(str).unique())
        if not options:
            st.info(
                "No valid governorate names are available in the CAMS Global monthly artifact."
            )
        else:
            selected_governorate = st.selectbox(
                "Governorate", options, key="global_gov"
            )
            reset_filters_button(
                {"global_gov": options[0]},
                key="reset_global_governorate",
            )
            selected = (
                cams_global.loc[
                    cams_global["name_en"].astype(str) == selected_governorate
                ]
                .sort_values("month_start_date")
                .copy()
            )
            selected["average_value"] = pd.to_numeric(
                selected["average_value"], errors="coerce"
            )
            selected = selected.dropna(subset=["month_start_date", "average_value"])
            if selected.empty:
                st.info(
                    "No valid monthly values are available for the selected governorate."
                )
            else:
                fig = px.line(
                    selected,
                    x="month_start_date",
                    y="average_value",
                    markers=True,
                )
                fig.update_layout(
                    height=320,
                    template="plotly_white",
                    xaxis_title="Month",
                    yaxis_title="CAMS Global PM2.5 (µg/m³)",
                )
                fig.update_traces(
                    line={"color": "#087f8c", "width": 3},
                    hovertemplate="%{x|%b %Y}<br>%{y:.2f} µg/m³<extra></extra>",
                )
                st.plotly_chart(fig, width="stretch")
                st.dataframe(selected, width="stretch", hide_index=True)
                csv_download(
                    selected,
                    label="Download CAMS Global Monthly Series (CSV)",
                    file_name=f"EAQI_cams_global_{selected_governorate}.csv",
                )
    st.caption(
        "CAMS Global monthly is a separate product from CAMS EAC4; the current data periods do not overlap."
    )

with tabs[3]:
    st.subheader("Join rules and limitations")
    st.markdown(
        """
- All temporal joins use exact UTC timestamp matches.
- No interpolation, forward-fill, or backfill is applied.
- OpenAQ sensor readings are not treated as the same measurement type as reanalysis output.
- The weather grid point is spatially distant from the OpenAQ sensor; the relationship is exploratory only.
- CAMS EAC4 is compared with one Cairo station over one month only.
- CAMS Global monthly covers 27 governorates and 12 months, but it is a different product and period from EAC4.
- Correlation does not imply causation and is not sufficient on its own to assess model quality.
        """
    )
    st.json(
        {
            "overall_readiness": kpi.get("overall_readiness", "unknown"),
            "blockers": kpi.get("blockers", []),
            "weather_reanalysis": w,
            "cams_eac4_vs_openaq": c,
        }
    )
source_footer(
    "OpenAQ observations + Open-Meteo + CAMS EAC4/CAMS Global artifacts",
    limitation="Correlation and exact joins do not establish causality; modeled sources are not ground observations.",
)
