from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from ui import apply_branding


from research_daily_forecast import (
    PERIOD_ORDER,
    load_daily_research_forecast,
    load_period_research_forecast,
)

DATA_PATH = Path(
    os.getenv(
        "EAQI_RESEARCH_DAILY_FORECAST_PATH",
        "/opt/eaqi-research-current/current_eaqi_daily_pm25_pm10_aqi_5day_all_governorates.csv",
    )
)
MANIFEST_PATH = Path(
    os.getenv(
        "EAQI_RESEARCH_DAILY_MANIFEST_PATH",
        str(DATA_PATH.with_name("run_manifest.json")),
    )
)
PERIOD_PATH = DATA_PATH.with_name("current_eaqi_period_pm25_pm10_5day_predictions.csv")
XLSX_PATH = DATA_PATH.with_suffix(".xlsx")


def _file_signature(paths: tuple[Path, ...]) -> tuple[tuple[str, int, int], ...]:
    signature = []
    for path in paths:
        try:
            stat = path.stat()
            signature.append((str(path), stat.st_size, stat.st_mtime_ns))
        except OSError:
            signature.append((str(path), -1, -1))
    return tuple(signature)


@st.cache_data(ttl=300, show_spinner="Verifying the five-day research forecast...")
def _load_research_batch(
    daily_path: str,
    manifest_path: str,
    period_path: str,
    signature: tuple[tuple[str, int, int], ...],
):
    del signature  # Sidecar and data-file changes create a new cache entry.
    daily_frame, run_manifest = load_daily_research_forecast(
        Path(daily_path), Path(manifest_path)
    )
    period_frame, _ = load_period_research_forecast(
        Path(period_path), Path(daily_path), Path(manifest_path)
    )
    return daily_frame, run_manifest, period_frame


st.set_page_config(
    page_title="EAQI | Five-Day Research Forecast", page_icon="🌫️", layout="wide"
)
apply_branding()
st.title("Five-Day Air Quality Research Forecast")
st.caption(
    "Research estimates for PM2.5 and PM10 by governorate, forecast date, and daily period."
)

st.warning(
    "Research use only — not an approved operational forecast or health advisory. "
    "The current model emulates CAMS EAC4 modeled reanalysis semantics; targets are not ground-station observations. "
    "Provider availability time for the GFS cycle has not been established; point-in-time eligibility therefore remains closed."
)


try:
    signatures = _file_signature(
        (
            DATA_PATH,
            MANIFEST_PATH,
            MANIFEST_PATH.with_name("run_manifest.sha256"),
            PERIOD_PATH,
            PERIOD_PATH.with_suffix(PERIOD_PATH.suffix + ".sha256"),
        )
    )
    daily, manifest, periods = _load_research_batch(
        str(DATA_PATH), str(MANIFEST_PATH), str(PERIOD_PATH), signatures
    )
except Exception as exc:
    st.error("Unable to load the forecast batch or pass its data-integrity checks.")
    st.code(str(exc))
    st.stop()

for frame in (daily, periods):
    frame["governorate_name"] = frame["governorate_name"].astype("string").str.strip()

origin = pd.Timestamp(manifest["forecast_origin_utc"])
generated = pd.Timestamp(manifest["generated_at_utc"])
meta = st.columns(4)
meta[0].metric("Governorates", f"{daily['governorate_name'].nunique()} / 27")
meta[1].metric("Forecast Days", str(daily["forecast_date"].nunique()))
meta[2].metric("Period Predictions", f"{len(periods):,}")
meta[3].metric("Release Status", "Research Only")
st.caption(
    f"Batch: {manifest.get('forecast_batch_id', 'N/A')} | "
    f"GFS cycle: {origin:%Y-%m-%d %H:%M} UTC | "
    f"Generated: {generated:%Y-%m-%d %H:%M} UTC | "
    f"Timezone: {manifest.get('timezone', 'Africa/Cairo')}"
)
st.caption(
    "Coverage: 26 governorates × 5 days × 3 periods × 2 pollutants = 780 predictions. "
    "Damietta is excluded because this workflow does not have qualified spatial support there."
)

period_labels = {
    "morning": "Morning (06:00–12:00)",
    "midday": "Midday (12:00–18:00)",
    "evening_night": "Evening / Night (18:00–06:00 next day)",
}
governorates = sorted(daily["governorate_name"].unique().tolist())
dates = sorted(daily["forecast_date"].unique().tolist())
left, middle, right = st.columns(3)
with left:
    selected_governorate = st.selectbox(
        "Governorate",
        governorates,
        index=governorates.index("Minya") if "Minya" in governorates else 0,
    )
with middle:
    selected_date = st.selectbox(
        "Date", dates, format_func=lambda x: pd.Timestamp(x).strftime("%A %d-%m-%Y")
    )
with right:
    selected_period = st.selectbox(
        "Period", PERIOD_ORDER, format_func=lambda x: period_labels[x]
    )

selected = periods[
    (periods["governorate_name"] == selected_governorate)
    & (periods["forecast_date"] == selected_date)
    & (periods["period"] == selected_period)
].copy()
if len(selected) != 2 or set(selected["pollutant"]) != {"PM25", "PM10"}:
    st.error(
        "The selected governorate and period do not have a complete pollutant pair; partial results are withheld."
    )
    st.stop()
values = selected.set_index("pollutant")["prediction_ug_m3"]
st.subheader(f"{selected_governorate} — {pd.Timestamp(selected_date):%d %B %Y}")
st.caption(period_labels[selected_period])
cards = st.columns(2)
cards[0].metric("PM2.5 Forecast", f"{values['PM25']:.1f} µg/m³")
cards[1].metric("PM10 Forecast", f"{values['PM10']:.1f} µg/m³")
st.caption(
    "These are period-average concentration estimates, not AQI. Period means are not converted into official AQI."
)

st.divider()
st.subheader("Selected Governorate Forecast Trajectory")
gov_period = periods[periods["governorate_name"] == selected_governorate]
for pollutant, label in (("PM25", "PM2.5"), ("PM10", "PM10")):
    chart = (
        gov_period[gov_period["pollutant"] == pollutant]
        .pivot(index="forecast_date", columns="period", values="prediction_ug_m3")
        .reindex(columns=PERIOD_ORDER)
    )
    chart.columns = [period_labels[c] for c in chart.columns]
    st.markdown(f"**{label} — µg/m³**")
    st.line_chart(chart, y_label="µg/m³")

st.divider()
st.subheader("Governorate Comparison for the Selected Period")
comparison = (
    periods[
        (periods["forecast_date"] == selected_date)
        & (periods["period"] == selected_period)
    ]
    .pivot(
        index=["governorate_code", "governorate_name"],
        columns="pollutant",
        values="prediction_ug_m3",
    )
    .reset_index()
)
comparison = comparison.sort_values("PM25", ascending=False)
st.dataframe(
    comparison.rename(
        columns={
            "governorate_name": "Governorate",
            "PM25": "PM2.5 (µg/m³)",
            "PM10": "PM10 (µg/m³)",
        }
    ).round(2),
    width="stretch",
    hide_index=True,
)
st.bar_chart(
    comparison.set_index("governorate_name")[["PM25", "PM10"]], y_label="µg/m³"
)

st.divider()
st.subheader("Daily Summary — Separate from Period Forecasts")
daily_selected = daily[daily["governorate_name"] == selected_governorate].sort_values(
    "forecast_date"
)
daily_chart = daily_selected.set_index("forecast_date")[
    ["PM25_daily_mean_24h_ug_m3", "PM10_daily_mean_24h_ug_m3"]
].rename(
    columns={
        "PM25_daily_mean_24h_ug_m3": "PM2.5 daily mean",
        "PM10_daily_mean_24h_ug_m3": "PM10 daily mean",
    }
)
st.line_chart(daily_chart, y_label="µg/m³")

daily_selected_date = daily_selected.loc[
    daily_selected["forecast_date"].astype(str) == str(selected_date)
]
if daily_selected_date.empty:
    st.warning("The selected date has no validated daily-summary record.")
else:
    daily_aqi = daily_selected_date.iloc[0]
    aqi_metric, category_metric, pollutant_metric = st.columns(3)
    aqi_metric.metric("Research 24-hour AQI", f"{int(daily_aqi['AQI_24h'])}")
    category_metric.metric("Research AQI Category", str(daily_aqi["AQI_category"]))
    pollutant_metric.metric(
        "Dominant AQI Pollutant",
        "PM2.5"
        if str(daily_aqi["dominant_pollutant"]).upper() == "PM25"
        else str(daily_aqi["dominant_pollutant"]),
    )

daily_aqi_display = daily_selected[
    ["forecast_date", "AQI_24h", "AQI_category", "dominant_pollutant", "AQI_method"]
].rename(
    columns={
        "forecast_date": "Forecast Date",
        "AQI_24h": "Research 24-hour AQI",
        "AQI_category": "Research AQI Category",
        "dominant_pollutant": "Dominant Pollutant",
        "AQI_method": "Calculation Method",
    }
)
st.dataframe(daily_aqi_display, width="stretch", hide_index=True)
st.caption(
    "Research-only derived daily AQI: calculated from the daily PM2.5 forecast using "
    "US EPA 2024 PM 24-hour breakpoints. This is not an official Egyptian AQI, "
    "not a live regulatory reading, and not a health advisory. Period-level PM2.5/PM10 "
    "forecasts above are kept separate and are never converted into AQI."
)

with st.expander("Forecast Details & Source Lineage"):
    st.dataframe(
        selected[
            [
                "pollutant",
                "prediction_ug_m3",
                "forecast_valid_time_utc",
                "forecast_lead_hours",
                "forecast_run_id",
                "gfs_source_file",
                "gfs_raw_sha256",
                "gfs_retrieved_at_utc",
                "gfs_provider_available_at_utc",
                "gfs_availability_verified",
                "prediction_model",
                "prediction_semantics",
            ]
        ],
        width="stretch",
        hide_index=True,
    )
    st.json(manifest.get("release_gates", {}))

st.subheader("Download Data")
c1, c2 = st.columns(2)
with c1:
    st.download_button(
        "Download All 780 Period Predictions (CSV)",
        data=periods.to_csv(index=False).encode("utf-8-sig"),
        file_name="EAQI_five_day_period_predictions_26governorates.csv",
        mime="text/csv",
    )
with c2:
    st.download_button(
        "Download Daily Summary (CSV)",
        data=daily.to_csv(index=False).encode("utf-8-sig"),
        file_name="EAQI_five_day_daily_summary_26governorates.csv",
        mime="text/csv",
    )
if XLSX_PATH.is_file():
    st.download_button(
        "Download Daily Summary (Excel)",
        data=XLSX_PATH.read_bytes(),
        file_name="EAQI_research_daily_forecast_5days_26governorates.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

st.info(
    "Usage limits: research forecast emulation only. No independent validation "
    "against qualified ground stations, no complete verification of provider availability time, and no production approval are in place."
)
