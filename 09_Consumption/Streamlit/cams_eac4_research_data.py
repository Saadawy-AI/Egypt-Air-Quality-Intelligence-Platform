"""Shared, memory-conscious loader for the large CAMS EAC4 research map artifact.

The returned DataFrame is a cached resource shared by the historical and seasonal
pages. Callers must treat it as read-only and create filtered copies before edits.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

REQUIRED_MAP_COLUMNS = {
    "valid_time_utc",
    "valid_time_cairo",
    "local_date",
    "local_hour",
    "local_period_code",
    "local_period_label",
    "governorate_code",
    "governorate_name",
    "pm25_ug_m3",
    "spatial_coverage_percent",
    "matched_grid_cells",
    "source_year",
}


@st.cache_resource(
    ttl=3600,
    max_entries=1,
    show_spinner="Loading the shared CAMS EAC4 research map...",
)
def load_cams_eac4_map_frame(path_text: str, modified_ns: int) -> pd.DataFrame:
    """Load only dashboard columns once and share the immutable frame across pages."""
    del modified_ns  # The file timestamp is part of the cache key.
    path = Path(path_text)
    if not path.is_file():
        raise FileNotFoundError(f"CAMS EAC4 research map is unavailable at {path}.")

    header = pd.read_csv(path, nrows=0)
    missing = sorted(REQUIRED_MAP_COLUMNS - set(header.columns))
    if missing:
        raise ValueError(f"CAMS EAC4 research map is missing columns: {missing}.")

    frame = pd.read_csv(
        path,
        usecols=sorted(REQUIRED_MAP_COLUMNS),
        dtype={
            "governorate_code": "string",
            "governorate_name": "string",
        },
    )
    frame["governorate_code"] = frame["governorate_code"].str.strip().str.zfill(2)
    frame["governorate_name"] = frame["governorate_name"].str.strip()
    frame["local_date"] = frame["local_date"].astype("string")
    frame["pm25_ug_m3"] = pd.to_numeric(frame["pm25_ug_m3"], errors="coerce")
    frame["local_hour"] = pd.to_numeric(frame["local_hour"], errors="coerce")

    if frame.empty or frame["pm25_ug_m3"].notna().sum() == 0:
        raise ValueError("CAMS EAC4 research map contains no usable PM2.5 values.")
    return frame


@st.cache_resource(
    ttl=3600,
    max_entries=1,
    show_spinner=False,
)
def load_cams_eac4_map_dates(path_text: str, modified_ns: int) -> tuple[str, ...]:
    """Cache sorted local dates so the large source frame is not rescanned per rerun."""
    frame = load_cams_eac4_map_frame(path_text, modified_ns)
    return tuple(sorted(frame["local_date"].dropna().unique().tolist()))


@st.cache_resource(
    ttl=3600,
    max_entries=1,
    show_spinner=False,
)
def load_cams_eac4_map_periods(
    path_text: str, modified_ns: int
) -> tuple[tuple[str, str], ...]:
    """Cache the small set of local period labels for the large map source."""
    frame = load_cams_eac4_map_frame(path_text, modified_ns)
    periods = (
        frame[["local_period_code", "local_period_label"]]
        .dropna()
        .drop_duplicates()
        .sort_values("local_period_code")
    )
    return tuple(
        (str(row.local_period_code), str(row.local_period_label))
        for row in periods.itertuples(index=False)
    )
