from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from common import EAC4_SNAPSHOT, page_intro, read_snapshot, render_footer

page_intro(
    "HISTORICAL REANALYSIS",
    "CAMS EAC4 Historical Analysis",
    "Explore the validated hourly and daily PM2.5 reanalysis product for the available January 2024 study window.",
)

try:
    payload = read_snapshot(EAC4_SNAPSHOT)
    daily = pd.DataFrame(payload.get("daily", []))
    hourly = pd.DataFrame(payload.get("hourly", []))
    monthly = pd.DataFrame(payload.get("monthly", []))
    if daily.empty or hourly.empty or len(monthly) != 27:
        raise ValueError("The EAC4 snapshot is missing expected hourly, daily, or monthly records.")
    daily["local_date"] = pd.to_datetime(daily["local_date"], errors="raise")
    daily["daily_mean_pm25_ug_m3"] = pd.to_numeric(daily["daily_mean_pm25_ug_m3"], errors="raise")
    hourly["pm25_ug_m3"] = pd.to_numeric(hourly["pm25_ug_m3"], errors="coerce")
except Exception as exc:
    st.error("The validated CAMS EAC4 snapshot could not be loaded.")
    st.caption(str(exc))
    st.stop()

st.info(
    f"Available period: {payload.get('period_start', '—')} to {payload.get('period_end', '—')} · "
    f"Generated: {payload.get('generated_at_utc', '—')} UTC"
)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Hourly records", f"{len(hourly):,}")
c2.metric("Daily records", f"{len(daily):,}")
c3.metric("Governorates", f"{monthly['governorate_code'].nunique():,}")
c4.metric("Monthly completeness", f"{(monthly['monthly_quality_status'] == 'COMPLETE').sum()} / 27")

governorates = sorted(daily["governorate_name"].dropna().unique())
selected = st.selectbox("Governorate", governorates, index=governorates.index("Cairo") if "Cairo" in governorates else 0)
selected_daily = daily.loc[daily["governorate_name"] == selected].sort_values("local_date")
fig = px.line(
    selected_daily,
    x="local_date",
    y="daily_mean_pm25_ug_m3",
    markers=True,
    labels={"local_date": "Date", "daily_mean_pm25_ug_m3": "Daily mean PM2.5 (µg/m³)"},
    title=f"Daily PM2.5 reanalysis · {selected}",
)
fig.update_traces(line_color="#087f8c", marker_color="#087f8c")
fig.update_layout(height=430, margin=dict(l=0, r=0, t=55, b=0))
st.plotly_chart(fig, use_container_width=True)

monthly["monthly_mean_daily_pm25_ug_m3"] = pd.to_numeric(monthly["monthly_mean_daily_pm25_ug_m3"], errors="coerce")
monthly_rank = monthly.sort_values("monthly_mean_daily_pm25_ug_m3", ascending=False)
fig = px.bar(
    monthly_rank.sort_values("monthly_mean_daily_pm25_ug_m3"),
    x="monthly_mean_daily_pm25_ug_m3",
    y="governorate_name",
    orientation="h",
    labels={"monthly_mean_daily_pm25_ug_m3": "Monthly mean PM2.5 (µg/m³)", "governorate_name": "Governorate"},
    title="January 2024 governorate comparison",
)
fig.update_traces(marker_color="#2997a0")
fig.update_layout(height=650, margin=dict(l=0, r=0, t=55, b=0))
st.plotly_chart(fig, use_container_width=True)

st.caption(
    "Data completeness: monthly product is independently checked against the daily product; "
    f"monthly verification status: {payload.get('independent_monthly_verification', 'not stated')}."
)
st.warning(
    "This published snapshot currently covers January 2024 only. CAMS EAC4 is modeled reanalysis, "
    "not an independent network of ground-station measurements. Do not generalize this single-month extract "
    "to a multi-year climatology."
)
render_footer()
