from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from ui import apply_branding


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

st.title("Published AI Air Quality Forecast")
st.caption(
    "Five-day rolling PM2.5 and PM10 outlook for Egyptian governorates, split into three daily periods."
)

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
    st.code(str(exc))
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
with col_gov:
    selected_code = st.selectbox(
        "Governorate",
        codes,
        format_func=lambda code: governorate_names.get(code, code),
    )
with col_date:
    selected_date = st.selectbox(
        "Date",
        available_dates,
        format_func=lambda value: datetime.fromisoformat(value).strftime("%Y-%m-%d"),
    )
with col_period:
    selected_period = st.selectbox(
        "Period",
        list(PERIOD_LABELS),
        format_func=lambda value: PERIOD_LABELS[value],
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
    st.line_chart(trend_chart)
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
    st.map(map_frame, latitude="lat", longitude="lon", size=12)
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
        st.bar_chart(shap_frame.set_index("feature")["contribution"])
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
