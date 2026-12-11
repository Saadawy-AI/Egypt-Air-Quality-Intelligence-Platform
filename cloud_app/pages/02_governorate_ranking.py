from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from common import RANKING_SNAPSHOT, page_intro, read_snapshot, render_footer

page_intro(
    "ANNUAL ANALYTICS",
    "Governorate PM2.5 Ranking",
    "Compare annual average PM2.5 concentration across Egypt using a validated 12-month CAMS Global analytics snapshot.",
)

try:
    payload = read_snapshot(RANKING_SNAPSHOT)
    ranking = pd.DataFrame(payload.get("ranking", []))
    if len(ranking) != 27 or ranking["governorate_code"].nunique() != 27:
        raise ValueError("Expected one validated annual ranking row for each of the 27 governorates.")
    ranking["pm25_average_12m_ugm3"] = pd.to_numeric(ranking["pm25_average_12m_ugm3"], errors="raise")
    ranking["temporal_coverage_pct"] = pd.to_numeric(ranking["temporal_coverage_pct"], errors="raise")
except Exception as exc:
    st.error("The validated annual ranking snapshot could not be loaded.")
    st.caption(str(exc))
    st.stop()

st.info(
    f"Reporting period: {payload.get('period_start', '—')} to {payload.get('period_end', '—')} · "
    f"Snapshot generated: {payload.get('generated_at_cairo', '—')}"
)
top = ranking.sort_values("pm25_average_12m_ugm3", ascending=False).iloc[0]
bottom = ranking.sort_values("pm25_average_12m_ugm3", ascending=True).iloc[0]
a, b, c = st.columns(3)
a.metric("Governorates covered", "27 / 27")
b.metric("Highest annual mean", f"{top['pm25_average_12m_ugm3']:.1f} µg/m³", str(top["name_en"]))
c.metric("Lowest annual mean", f"{bottom['pm25_average_12m_ugm3']:.1f} µg/m³", str(bottom["name_en"]))

chart = ranking.sort_values("pm25_average_12m_ugm3", ascending=True)
fig = px.bar(
    chart,
    x="pm25_average_12m_ugm3",
    y="name_en",
    orientation="h",
    color="pm25_average_12m_ugm3",
    color_continuous_scale=["#9ed8d9", "#087f8c", "#16445b"],
    labels={"pm25_average_12m_ugm3": "Annual average PM2.5 (µg/m³)", "name_en": "Governorate"},
    title="12-month average PM2.5 by governorate",
)
fig.update_layout(height=760, margin=dict(l=0, r=0, t=55, b=0), coloraxis_showscale=False)
st.plotly_chart(fig, use_container_width=True)

display = ranking.sort_values("pollution_rank")[[
    "pollution_rank", "name_en", "name_ar", "pm25_average_12m_ugm3",
    "temporal_coverage_pct", "months_present",
]].copy()
display.columns = ["Rank", "Governorate", "المحافظة", "PM2.5 average (µg/m³)", "Temporal coverage (%)", "Months present"]
st.dataframe(display, use_container_width=True, hide_index=True)

st.warning(
    "CAMS Global values are atmospheric model output, not direct ground-monitor readings. "
    "The ranking is descriptive for the stated period and is not a regulatory compliance assessment."
)
render_footer()
