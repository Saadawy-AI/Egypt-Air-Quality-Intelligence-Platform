import json
import logging
import os
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px

from ui import (
    apply_branding,
    csv_download,
    page_header,
    safe_technical_details,
    source_footer,
    top_metadata,
)


logger = logging.getLogger("EAQIGovernorateRanking")
SNAPSHOT_PATH = Path(
    os.getenv(
        "EAQI_ANALYTICS_SNAPSHOT_PATH", "/opt/eaqi-analytics/ranking_snapshot.json"
    )
)

REQUIRED_COLUMNS = {
    "pollution_rank",
    "governorate_code",
    "name_en",
    "name_ar",
    "pm25_average_12m_ugm3",
    "temporal_coverage_pct",
    "months_present",
    "min_monthly_temporal_coverage_pct",
    "min_monthly_spatial_coverage_pct",
}


@st.cache_data(ttl=300)
def load_snapshot(path_text: str, modified_ns: int):
    del modified_ns  # Cache key changes whenever the published file is replaced.
    path = Path(path_text)
    if not path.is_file():
        raise FileNotFoundError(
            f"Delta Gold ranking snapshot is not available at {path}. "
            "Run the Databricks snapshot-export job and place its output at this path."
        )

    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("validation_status") != "passed":
        raise ValueError("The analytics snapshot is not marked as validated.")

    rows = payload.get("ranking") or []
    if len(rows) != 27:
        raise ValueError(f"Expected 27 governorate rows, found {len(rows)}.")

    ranking = pd.DataFrame.from_records(rows)
    missing = sorted(REQUIRED_COLUMNS - set(ranking.columns))
    if missing:
        raise ValueError(f"Ranking snapshot is missing columns: {missing}")

    ranking["pollution_rank"] = pd.to_numeric(
        ranking["pollution_rank"], errors="raise"
    ).astype(int)
    ranking["pm25_average_12m_ugm3"] = pd.to_numeric(
        ranking["pm25_average_12m_ugm3"], errors="raise"
    )
    ranking["temporal_coverage_pct"] = pd.to_numeric(
        ranking["temporal_coverage_pct"], errors="raise"
    )
    ranking["months_present"] = pd.to_numeric(
        ranking["months_present"], errors="raise"
    ).astype(int)

    if (ranking["months_present"] != 12).any():
        raise ValueError(
            "Snapshot contains governorates with incomplete 12-month coverage."
        )
    if (
        pd.to_numeric(ranking["min_monthly_temporal_coverage_pct"]).min() < 95
        or pd.to_numeric(ranking["min_monthly_spatial_coverage_pct"]).min() < 95
    ):
        raise ValueError(
            "Snapshot does not meet the 95% temporal/spatial coverage rules."
        )

    ranking["name_en"] = ranking["name_en"].astype("string").str.strip()
    ranking = ranking.sort_values(
        ["pollution_rank", "name_en"], ascending=[True, True]
    ).reset_index(drop=True)
    return payload, ranking


st.set_page_config(
    page_title="Egypt Overview | EAQI",
    page_icon=":material/dashboard:",
    layout="wide",
)
apply_branding()
page_header(
    "Egypt Overview",
    "Executive PM2.5 ranking across the latest complete 12-month publication window.",
    section="NATIONAL AIR QUALITY INTELLIGENCE",
    badge="Validated Publication",
    badge_type="validated",
)

try:
    snapshot, ranking = load_snapshot(
        str(SNAPSHOT_PATH),
        SNAPSHOT_PATH.stat().st_mtime_ns if SNAPSHOT_PATH.exists() else 0,
    )
except Exception as exc:
    logger.exception("Could not load validated Delta Gold ranking snapshot")
    st.error("Unable to load the published Delta Gold analytics snapshot.")
    st.info(
        "The analytics dashboard is sourced from Delta Lake through Databricks; "
        "no PostgreSQL OLAP reads are performed."
    )
    safe_technical_details("Technical details", exc)
    st.stop()

period_start = snapshot.get("period_start", "—")
period_end = snapshot.get("period_end", "—")
st.info(
    f"Period: {period_start} to {period_end} — 12 complete months (Africa/Cairo calendar)"
)

generated_at = snapshot.get("generated_at_cairo")
if not generated_at and snapshot.get("generated_at_utc"):
    generated_at = (
        pd.Timestamp(snapshot["generated_at_utc"].replace("Z", "+00:00"))
        .tz_convert("Africa/Cairo")
        .isoformat()
    )
if generated_at:
    refresh_label = str(generated_at)
else:
    refresh_label = "Not recorded"
top_metadata(
    refresh=refresh_label,
    timezone="Africa/Cairo",
    coverage="27 governorates · 12 complete months",
    data_type="CAMS Global modeled PM2.5",
)
st.caption(
    "National mean is unweighted across governorates. These values are model-derived, "
    "not ground-station observations or regulatory measurements."
)

top = ranking.iloc[0]
bottom = ranking.iloc[-1]
col1, col2, col3 = st.columns(3)
col1.metric(
    "Highest PM2.5 Governorate",
    top["name_en"],
    f"{top['pm25_average_12m_ugm3']:.2f} μg/m³",
)
col2.metric(
    "Lowest PM2.5 Governorate",
    bottom["name_en"],
    f"{bottom['pm25_average_12m_ugm3']:.2f} μg/m³",
)
col3.metric(
    "Eligible Governorates", f"{len(ranking)} / 27", "12 months per governorate"
)

st.subheader("Governorate Ranking — Highest to Lowest PM2.5")
chart = ranking.sort_values("pm25_average_12m_ugm3", ascending=True).copy()
fig = px.bar(
    chart,
    x="pm25_average_12m_ugm3",
    y="name_en",
    orientation="h",
    text=chart["pm25_average_12m_ugm3"].round(2),
    color="pm25_average_12m_ugm3",
    color_continuous_scale=["#48b6c4", "#087f8c", "#e7b64a", "#d95f59"],
    labels={
        "pm25_average_12m_ugm3": "12-month mean PM2.5 (µg/m³)",
        "name_en": "Governorate",
    },
    title="Average PM2.5 by Egyptian Governorate",
)
fig.update_layout(
    height=760,
    template="plotly_white",
    coloraxis_showscale=True,
    coloraxis_colorbar={"title": "µg/m³"},
    margin={"l": 120, "r": 25, "t": 65, "b": 55},
)
fig.update_traces(
    texttemplate="%{text:.2f}",
    textposition="outside",
    hovertemplate="<b>%{y}</b><br>%{x:.2f} µg/m³<extra></extra>",
)
st.plotly_chart(fig, width="stretch")

display = ranking.rename(
    columns={
        "pollution_rank": "Rank",
        "governorate_code": "Governorate Code",
        "name_en": "Governorate",
        "pm25_average_12m_ugm3": "12-Month Mean PM2.5 (µg/m³)",
        "temporal_coverage_pct": "Temporal Coverage (%)",
        "months_present": "Months Present",
        "min_monthly_spatial_coverage_pct": "Minimum Monthly Spatial Coverage (%)",
    }
)
st.dataframe(
    display[
        [
            "Rank",
            "Governorate Code",
            "Governorate",
            "12-Month Mean PM2.5 (µg/m³)",
            "Temporal Coverage (%)",
            "Months Present",
            "Minimum Monthly Spatial Coverage (%)",
        ]
    ],
    width="stretch",
    hide_index=True,
)
csv_download(
    display[
        [
            "Rank",
            "Governorate Code",
            "Governorate",
            "12-Month Mean PM2.5 (µg/m³)",
            "Temporal Coverage (%)",
            "Months Present",
            "Minimum Monthly Spatial Coverage (%)",
        ]
    ],
    label="Download Governorate Ranking (CSV)",
    file_name="EAQI_governorate_pm25_ranking.csv",
)
st.warning(
    "Model-output disclaimer: PM2.5 values are atmospheric-model estimates and may not represent "
    "ground monitoring conditions. They must not be used as regulatory observations or health alerts."
)

source = snapshot.get("source") or {}
st.caption(
    "Data source: Open-Meteo / CAMS Global. Values are generated by an atmospheric model "
    "at approximately 45 km spatial resolution; they are not ground-station observations or regulatory reference data. "
    "Monthly means are derived from daily spatially weighted averages using CAMS grid cells "
    "and reference governorate boundaries from CAPMAS."
)
st.caption(
    "Publication source: Delta Gold / Unity Catalog. Transformations and Star Schema construction "
    "and ranking are implemented in Databricks with PySpark. This page presents the monthly ranking; "
    "the AQI Monitoring page presents hourly status and forecasts. ML features are not enabled here."
)
source_footer(
    "Open-Meteo / CAMS Global via Delta Gold / Unity Catalog",
    limitation="Modeled PM2.5 estimates; not ground-station or regulatory observations.",
)
