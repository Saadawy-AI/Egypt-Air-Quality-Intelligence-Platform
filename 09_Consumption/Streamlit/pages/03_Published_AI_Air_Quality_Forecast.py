from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import plotly.express as px
import pydeck as pdk

from ui import (
    apply_branding,
    page_header,
    provenance_banner,
    reset_filters_button,
    safe_technical_details,
    source_footer,
    top_metadata,
)


from forecast_dashboard import (
    filter_forecast_records,
    load_published_forecast_snapshot,
)

CAIRO = ZoneInfo("Africa/Cairo")
SNAPSHOT_PATH = Path(
    os.getenv(
        "EAQI_FORECAST_SNAPSHOT_PATH", "/opt/eaqi-forecast/forecast_snapshot.json"
    )
)


def _string_items(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    try:
        return [str(item) for item in value if item is not None]
    except TypeError:
        return [str(value)]


PERIOD_LABELS = {
    "MORNING": "Morning | 06:00–12:00",
    "MIDDAY": "Midday | 12:00–18:00",
    "EVENING_NIGHT": "Evening & Night | 18:00–06:00 next day",
}
POLLUTANT_LABELS = {"PM25": "PM2.5", "PM10": "PM10"}

st.set_page_config(
    page_title="Published AI Air Quality Forecast | EAQI",
    page_icon="🌫️",
    layout="wide",
)
apply_branding()
page_header(
    "Approved Five-Day Forecast",
    "Published PM2.5 and PM10 outlook for validated, release-approved forecast batches.",
    section="APPROVED ANALYTICS",
    badge="Approved Publication",
    badge_type="validated",
)
provenance_banner("APPROVED PUBLICATION · VALIDATED RELEASE SNAPSHOT", "validated")

st.info(
    "Only forecast batches that pass data validation and the publication approval gate are displayed. "
    "CAMS and Open-Meteo values remain source-model outputs, not ground-station measurements."
)

try:
    product = load_published_forecast_snapshot(
        SNAPSHOT_PATH, local_now=datetime.now(CAIRO)
    )
except FileNotFoundError:
    st.info(
        "No Forecast Gold snapshot is currently published to the dashboard path. "
        "The interface is configured, but experimental values and predictions from an unqualified model are intentionally withheld."
    )
    st.caption(f"Expected snapshot path: {SNAPSHOT_PATH}")
    st.subheader("Rolling Forecast Window")
    today = datetime.now(CAIRO).date()
    dates = pd.date_range(today + pd.Timedelta(days=1), periods=5, freq="D")
    st.dataframe(
        pd.DataFrame(
            {
                "Day": [item.strftime("%A") for item in dates],
                "Date": [item.date().isoformat() for item in dates],
                "Forecast Status": ["Awaiting a published batch"] * 5,
            }
        ),
        hide_index=True,
        width="stretch",
    )
    st.stop()
except Exception as exc:
    st.error("Forecast Gold validation failed; forecast display has been stopped.")
    safe_technical_details("Technical details", exc)
    st.stop()

snapshot = product.snapshot
records = list(product.records)
available_dates = list(product.available_dates)

st.success(
    f"Validated published batch loaded — "
    f"Batch: {snapshot.get('forecast_batch_id', '—')}"
)
metadata_left, metadata_mid, metadata_right = st.columns(3)
metadata_left.metric("Model Version", snapshot.get("model_version", "—"))
metadata_mid.metric("Target Semantics", snapshot.get("target_semantics", "—"))
metadata_right.metric("Complete Forecast Days", f"{len(available_dates)} / 5")
st.caption(
    f"Last successful refresh: {snapshot.get('generated_at_cairo') or snapshot.get('generated_at_utc') or 'Not recorded'}"
)
top_metadata(
    refresh=snapshot.get("generated_at_cairo")
    or snapshot.get("generated_at_utc")
    or "Not recorded",
    timezone=snapshot.get("reporting_timezone", "Africa/Cairo"),
    coverage=f"{len(snapshot.get('governorate_codes') or []) or 27} governorates × 5 dates × 3 periods × PM2.5/PM10",
    data_type="Release-approved modeled concentration",
)

with st.expander("Batch Quality Report", expanded=False):
    st.json(product.report.to_dict())
    if product.report.incomplete_dates:
        st.info(
            "Incomplete dates are disabled: "
            + ", ".join(product.report.incomplete_dates)
        )

if not available_dates:
    st.error(
        "No complete forecast dates are currently available for the required 27 governorates × 3 periods × 2 pollutants. "
        "Partial coverage will not be presented as a complete forecast."
    )
    st.stop()

governorate_dimension = snapshot.get("governorates") or []
governorate_names: dict[str, str] = {}
governorate_geo: dict[str, dict] = {}
for item in governorate_dimension:
    if not isinstance(item, dict):
        continue
    code = str(item.get("governorate_code", item.get("code", ""))).strip().zfill(2)
    if code:
        governorate_names[code] = str(item.get("name_en") or code).strip()
        governorate_geo[code] = item

codes = sorted({str(row["governorate_code"]).strip().zfill(2) for row in records})
if set(codes) != set(
    str(code).strip().zfill(2) for code in snapshot["governorate_codes"]
):
    st.error(
        "Forecast governorate codes do not match the published geographic dimension."
    )
    st.stop()

st.subheader("Forecast Selection")
col_gov, col_date, col_period = st.columns([1.3, 1, 1.3])
for key, value in (
    ("published_forecast_governorate", codes[0]),
    ("published_forecast_date", available_dates[0]),
    ("published_forecast_period", list(PERIOD_LABELS)[0]),
):
    st.session_state.setdefault(key, value)
with col_gov:
    selected_code = st.selectbox(
        "Governorate",
        codes,
        format_func=lambda code: governorate_names.get(code, code),
        key="published_forecast_governorate",
    )
with col_date:
    selected_date = st.selectbox(
        "Date",
        available_dates,
        format_func=lambda value: datetime.fromisoformat(value).strftime("%Y-%m-%d"),
        key="published_forecast_date",
    )
with col_period:
    selected_period = st.selectbox(
        "Period",
        list(PERIOD_LABELS),
        format_func=lambda value: PERIOD_LABELS[value],
        key="published_forecast_period",
    )
reset_filters_button(
    {
        "published_forecast_governorate": codes[0],
        "published_forecast_date": available_dates[0],
        "published_forecast_period": list(PERIOD_LABELS)[0],
        "published_map_pollutant": "PM25",
    },
    key="reset_published_forecast_filters",
)

selected_rows = filter_forecast_records(
    records,
    governorate_code=selected_code,
    forecast_date=selected_date,
    period_code=selected_period,
)
by_pollutant = {str(row["pollutant"]).upper(): row for row in selected_rows}
if set(by_pollutant) != {"PM25", "PM10"}:
    st.error(
        "The selected period does not contain both pollutants; results have been withheld."
    )
    st.stop()

pm25 = by_pollutant["PM25"]
pm10 = by_pollutant["PM10"]
st.divider()
st.subheader(
    f"Forecast — {governorate_names.get(selected_code, selected_code)} — "
    f"{selected_date} — {PERIOD_LABELS[selected_period]}"
)

metric_a, metric_b = st.columns(2)
for column, pollutant, row in [
    (metric_a, "PM2.5", pm25),
    (metric_b, "PM10", pm10),
]:
    value = float(row["prediction"])
    column.metric(pollutant, f"{value:.2f} µg/m³")
    calibrated = snapshot.get("prediction_intervals_calibrated") is True
    lower, upper = row.get("lower_bound"), row.get("upper_bound")
    if calibrated and lower is not None and upper is not None:
        column.caption(
            f"Calibrated prediction interval: {float(lower):.2f} – {float(upper):.2f} µg/m³"
        )
    else:
        column.caption(
            "Prediction intervals are withheld because statistical calibration is not approved for this release."
        )

lineage = sorted(
    {
        value
        for row in selected_rows
        for value in _string_items(row.get("source_cohorts"))
    }
)
run_ids = sorted(
    {
        value
        for row in selected_rows
        for value in _string_items(row.get("source_model_run_ids"))
    }
)
freshness = [
    float(row["source_freshness_minutes"])
    for row in selected_rows
    if row.get("source_freshness_minutes") is not None
]
info_cols = st.columns(3)
info_cols[0].caption(
    "Data Sources: " + (", ".join(lineage) if lineage else "Not documented")
)
info_cols[1].caption(
    "Source Model Runs: " + (", ".join(run_ids) if run_ids else "Not documented")
)
info_cols[2].caption(
    "Source Freshness: "
    + (f"up to {max(freshness):.0f} minutes" if freshness else "Not documented")
)

st.divider()
st.subheader("Forecast Trend Across Available Dates and Periods")
governorate_rows = [
    row
    for row in records
    if str(row["governorate_code"]).strip().zfill(2) == selected_code
]
trend = pd.DataFrame(governorate_rows)
if not trend.empty:
    period_order = {"MORNING": 0, "MIDDAY": 1, "EVENING_NIGHT": 2}
    trend["period_order"] = trend["period_code"].map(period_order)
    trend["slot"] = trend["forecast_date"] + " · " + trend["period_code"]
    trend = trend.sort_values(["forecast_date", "period_order"])
    trend_chart = trend.pivot_table(
        index="slot", columns="pollutant", values="prediction", aggfunc="first"
    )
    trend_long = trend_chart.reset_index().melt(
        id_vars="slot", var_name="Pollutant", value_name="Concentration (µg/m³)"
    )
    fig = px.line(
        trend_long,
        x="slot",
        y="Concentration (µg/m³)",
        color="Pollutant",
        markers=True,
        color_discrete_map={"PM25": "#087f8c", "PM10": "#d49a32"},
    )
    fig.update_layout(height=380, template="plotly_white", hovermode="x unified")
    fig.update_traces(
        hovertemplate="%{x}<br>%{y:.2f} µg/m³<extra>%{fullData.name}</extra>"
    )
    st.plotly_chart(fig, width="stretch")
    st.download_button(
        "Download Governorate Forecast (CSV)",
        data=trend.drop(columns=["period_order"], errors="ignore")
        .to_csv(index=False)
        .encode("utf-8-sig"),
        file_name=f"EAQI_{selected_code}_{selected_date}_forecast.csv",
        mime="text/csv",
    )

st.divider()
st.subheader("Source Comparison")
comparison_rows = snapshot.get("source_comparisons") or []
comparison_rows = [
    row
    for row in comparison_rows
    if str(row.get("governorate_code", "")).strip().zfill(2) == selected_code
    and str(row.get("forecast_date", "")) == selected_date
    and str(row.get("period_code", "")).upper() == selected_period
]
if comparison_rows:
    st.dataframe(pd.DataFrame(comparison_rows), width="stretch", hide_index=True)
else:
    st.info(
        "No qualified source comparison is available for this period in the published snapshot."
    )

st.divider()
st.subheader("Governorate Forecast Map")
map_pollutant = st.radio(
    "Pollutant Displayed on Map",
    ["PM25", "PM10"],
    horizontal=True,
    format_func=lambda value: POLLUTANT_LABELS[value],
    key="published_map_pollutant",
)
map_records = [
    row
    for row in records
    if str(row["forecast_date"]) == selected_date
    and str(row["period_code"]).upper() == selected_period
    and str(row["pollutant"]).upper() == map_pollutant
]
map_rows = []
for row in map_records:
    code = str(row["governorate_code"]).strip().zfill(2)
    geo = governorate_geo.get(code, {})
    latitude = geo.get("latitude", geo.get("lat"))
    longitude = geo.get("longitude", geo.get("lon"))
    if latitude is not None and longitude is not None:
        map_rows.append(
            {
                "lat": float(latitude),
                "lon": float(longitude),
                "prediction": float(row["prediction"]),
                "governorate": governorate_names.get(code, code),
            }
        )
if map_rows:
    map_frame = pd.DataFrame(map_rows)
    map_min = float(map_frame["prediction"].min())
    map_max = float(map_frame["prediction"].max())
    map_frame["radius"] = 14000 + 26000 * (
        (map_frame["prediction"] - map_min) / (map_max - map_min)
        if map_max > map_min
        else 0.0
    )
    normalized = (
        (map_frame["prediction"] - map_min) / (map_max - map_min)
        if map_max > map_min
        else pd.Series(0.0, index=map_frame.index)
    )
    map_frame["fill_red"] = normalized.map(
        lambda value: (
            72
            if value <= 0.25
            else 8
            if value <= 0.50
            else 227
            if value <= 0.75
            else 217
        )
    )
    map_frame["fill_green"] = normalized.map(
        lambda value: (
            152
            if value <= 0.25
            else 127
            if value <= 0.50
            else 179
            if value <= 0.75
            else 95
        )
    )
    map_frame["fill_blue"] = normalized.map(
        lambda value: (
            210
            if value <= 0.25
            else 145
            if value <= 0.50
            else 34
            if value <= 0.75
            else 68
        )
    )
    layer = pdk.Layer(
        "ScatterplotLayer",
        data=map_frame,
        get_position="[lon, lat]",
        get_radius="radius",
        get_fill_color="[fill_red, fill_green, fill_blue, 215]",
        pickable=True,
        stroked=True,
        filled=True,
        line_width_min_pixels=1,
    )
    deck = pdk.Deck(
        layers=[layer],
        initial_view_state=pdk.ViewState(
            latitude=26.8,
            longitude=30.2,
            zoom=5.2,
            pitch=0,
        ),
        map_style=None,
        tooltip={
            "html": "<b>{governorate}</b><br/>"
            f"{POLLUTANT_LABELS[map_pollutant]}: "
            "{prediction} µg/m³",
            "style": {"backgroundColor": "#ffffff", "color": "#14243b"},
        },
    )
    st.pydeck_chart(deck, width="stretch", height=520)
    st.caption(
        f"Forecast map scale: {map_min:.2f}–{map_max:.2f} µg/m³ "
        f"for {POLLUTANT_LABELS[map_pollutant]} on the selected date and period."
    )
    st.dataframe(
        map_frame.sort_values("prediction", ascending=False),
        width="stretch",
        hide_index=True,
    )
else:
    st.info(
        "Map unavailable: governorate coordinates were not included in the published snapshot."
    )

st.divider()
st.subheader("Model Explainability — SHAP")
shap_rows = snapshot.get("shap_explanations") or []
shap_rows = [
    row
    for row in shap_rows
    if str(row.get("governorate_code", "")).strip().zfill(2) == selected_code
    and str(row.get("forecast_date", "")) == selected_date
    and str(row.get("period_code", "")).upper() == selected_period
]
if shap_rows:
    shap_frame = pd.DataFrame(shap_rows)
    if "contribution" in shap_frame:
        shap_frame["abs_contribution"] = shap_frame["contribution"].abs()
        shap_frame = shap_frame.sort_values("abs_contribution", ascending=False).head(
            12
        )
        shap_frame = shap_frame.sort_values("contribution", ascending=True)
        fig = px.bar(
            shap_frame,
            x="contribution",
            y="feature",
            orientation="h",
            color="contribution",
            color_continuous_scale=["#d66a45", "#cbd6df", "#087f8c"],
            labels={"contribution": "SHAP contribution", "feature": "Feature"},
        )
        fig.update_layout(
            height=420,
            template="plotly_white",
            margin={"l": 140, "r": 25, "t": 35, "b": 55},
        )
        st.plotly_chart(fig, width="stretch")
    st.dataframe(shap_frame, width="stretch", hide_index=True)
else:
    st.info(
        "SHAP explanations are unavailable or no explainability artifact has been approved for this release."
    )

st.divider()
st.subheader("Previous Forecast Runs")
history_rows = snapshot.get("history_records") or []
history_rows = [
    row
    for row in history_rows
    if str(row.get("governorate_code", "")).strip().zfill(2) == selected_code
    and str(row.get("forecast_date", "")) == selected_date
    and str(row.get("period_code", "")).upper() == selected_period
]
if history_rows:
    st.dataframe(pd.DataFrame(history_rows), width="stretch", hide_index=True)
else:
    st.info(
        "Previous forecast-cycle records were not included in the published snapshot."
    )

st.divider()
with st.expander("Model Performance Monitoring"):
    model_metrics = snapshot.get("model_metrics") or []
    if model_metrics:
        st.dataframe(pd.DataFrame(model_metrics), width="stretch", hide_index=True)
    else:
        st.info("Detailed performance metrics are unavailable in this release.")
    monitoring_report = snapshot.get("monitoring_report") or {}
    if monitoring_report:
        st.subheader("Drift & Retraining Status")
        st.json(monitoring_report)
    else:
        st.info("Drift-monitoring results were not included in this release.")

st.caption(
    "Important: PM2.5 and PM10 values are period concentration forecasts, not official AQI values. "
    "This page does not convert six- or twelve-hour period means into health categories or official alerts."
)
source_footer(
    "Release-approved Forecast Gold snapshot",
    limitation="Modeled concentration forecasts are not ground observations or health alerts.",
)
