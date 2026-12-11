from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from common import AQI_SNAPSHOT, CATEGORY_NAMES, page_intro, read_snapshot, render_footer

page_intro(
    "NATIONAL MONITORING",
    "Air Quality Across Egypt",
    "Explore the latest published provider AQI snapshot for all 27 governorates, with hourly history and forecast context.",
)

try:
    payload = read_snapshot(AQI_SNAPSHOT)
    current = pd.DataFrame(payload.get("current", []))
    series = pd.DataFrame(payload.get("series", []))
    if len(current) != 27 or series.empty:
        raise ValueError("The AQI snapshot does not meet the 27-governorate publication contract.")
    if current["governorate_code"].nunique() != 27:
        raise ValueError("The current AQI snapshot contains duplicate or missing governorates.")
except Exception as exc:
    st.error("The published AQI snapshot could not be loaded.")
    st.caption(str(exc))
    st.stop()

current["overall_aqi"] = pd.to_numeric(current["overall_aqi"], errors="raise")
current["category"] = current["category_code"].map(CATEGORY_NAMES).fillna(current["category_code"])
current = current.sort_values("overall_aqi", ascending=False).reset_index(drop=True)
series["overall_aqi"] = pd.to_numeric(series["overall_aqi"], errors="coerce")
series["event_time_cairo"] = pd.to_datetime(series["event_time_cairo"], errors="coerce")
series["is_forecast"] = series["is_forecast"].astype(bool)

generated = payload.get("generated_at_cairo", "Not available")
latest_hour = payload.get("latest_common_model_hour_cairo", "Not available")
retrieval_age = payload.get("source_retrieval_age_minutes", "—")
source = payload.get("source", {})
quality = payload.get("quality", {})

st.info(
    f"Published snapshot generated: {generated} · Latest common model hour: {latest_hour}. "
    "This public deployment is snapshot-backed, not a live streaming connection."
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Governorates", f"{current['governorate_code'].nunique():,} / 27")
c2.metric("National mean AQI", f"{current['overall_aqi'].mean():.0f}")
c3.metric("Highest governorate AQI", f"{current.iloc[0]['overall_aqi']:.0f}", current.iloc[0]["name_en"])
c4.metric("Source retrieval age", f"{float(retrieval_age):.0f} min" if isinstance(retrieval_age, (int, float)) else str(retrieval_age))

st.markdown("### Governorate snapshot")
left, right = st.columns([1.1, 1])
with left:
    fig = px.bar(
        current.head(12).sort_values("overall_aqi"),
        x="overall_aqi",
        y="name_en",
        color="category",
        orientation="h",
        text="overall_aqi",
        labels={"overall_aqi": "Provider AQI", "name_en": "Governorate", "category": "AQI category"},
        title="12 highest reported governorate AQI values",
    )
    fig.update_layout(height=470, margin=dict(l=0, r=10, t=55, b=0), legend_title_text="")
    st.plotly_chart(fig, use_container_width=True)
with right:
    selected_name = st.selectbox("Explore hourly trend", sorted(current["name_en"].dropna().unique()))
    selected_code = current.loc[current["name_en"] == selected_name, "governorate_code"].iloc[0]
    trend = series.loc[series["governorate_code"].astype(str).str.zfill(2) == str(selected_code).zfill(2)].copy()
    trend = trend.sort_values("event_time_cairo")
    fig = px.line(
        trend,
        x="event_time_cairo",
        y="overall_aqi",
        color="is_forecast",
        markers=False,
        labels={"event_time_cairo": "Cairo local time", "overall_aqi": "Provider AQI", "is_forecast": "Forecast period"},
        title=f"Hourly AQI context · {selected_name}",
        color_discrete_map={False: "#087f8c", True: "#e49b35"},
    )
    fig.update_layout(height=470, margin=dict(l=0, r=10, t=55, b=0), legend_title_text="")
    st.plotly_chart(fig, use_container_width=True)

st.markdown("### All governorates")
display = current[["current_rank", "name_en", "name_ar", "overall_aqi", "category", "dominant_pollutant_code", "aqi_pm25", "aqi_pm10", "aqi_no2", "aqi_o3", "aqi_so2", "aqi_co"]].copy()
display.columns = ["Rank", "Governorate", "المحافظة", "AQI", "Category", "Dominant pollutant", "PM2.5", "PM10", "NO₂", "O₃", "SO₂", "CO"]
st.dataframe(display, use_container_width=True, hide_index=True)

st.markdown("### Source and interpretation")
st.caption(
    f"Provider: {source.get('provider', '—')} · Model: {source.get('model', '—')} · "
    f"Completeness: {quality.get('current_snapshot_governorates', '—')} / {quality.get('expected_governorates', 27)} governorates."
)
st.warning(
    "These are CAMS Global model-derived estimates distributed by Open-Meteo, not ground-station observations "
    "or regulatory-certified measurements. AQI values are provider-calculated sub-indices and should not be used "
    "as an official public-health alert."
)
render_footer()
