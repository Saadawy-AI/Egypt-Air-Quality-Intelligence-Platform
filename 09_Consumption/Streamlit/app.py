import json
import logging
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from ui import apply_branding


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
    page_title="Governorate PM2.5 Ranking | EAQI",
    page_icon="🌍",
    layout="wide",
)
apply_branding()

st.title("Egypt Governorate Pollution Ranking")
st.caption(
    "Governorate ranking by average PM2.5 concentration across the latest complete 12-month period."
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
    st.code(str(exc))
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
    st.caption(f"Latest approved publication (Cairo time): {generated_at}")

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
chart = ranking[["name_en", "pm25_average_12m_ugm3"]].copy()
chart = chart.set_index("name_en")
st.bar_chart(chart, horizontal=True)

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
