from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st
import plotly.express as px

from cams_eac4_research_data import load_cams_eac4_map_frame
from seasonal_analytics import (
    SEASON_ORDER,
    build_daily_governorate_profile,
    build_national_daily_profile,
    build_season_coverage,
    season_label,
)
from ui import (
    apply_branding,
    csv_download,
    page_footer,
    page_header,
    provenance_banner,
    reset_filters_button,
    safe_technical_details,
    source_footer,
    top_metadata,
)

logger = logging.getLogger("EAQISeasonalAnalytics")
DATA_PATH = Path(
    os.getenv(
        "EAQI_CAMS_EAC4_RESEARCH_MAP_PATH",
        "/opt/eaqi-analytics/cams_eac4_map_research_2024_2025.csv",
    )
)
MANIFEST_PATH = DATA_PATH.with_name("cams_eac4_map_research_2024_2025_manifest.json")
GEO_PATH = Path(
    os.getenv(
        "EAQI_CAPMAS_GEOJSON_PATH",
        "/opt/eaqi-analytics/capmas_governorates_2017_validated.geojson",
    )
)
NATIONAL_LABEL = "Egypt — unweighted mean across 27 governorates"


def load_seasonal_source(
    csv_path: str,
    csv_mtime_ns: int,
    manifest_path: str,
    manifest_mtime_ns: int,
) -> tuple[pd.DataFrame, dict]:
    """Validate provenance and return the process-shared, read-only CAMS frame."""
    del manifest_mtime_ns
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    expected_status = "RESEARCH_ONLY_NOT_VALIDATED_GOLD_NOT_PRODUCTION"
    if manifest.get("status") != expected_status:
        raise ValueError(
            "Seasonal source is not explicitly classified as research-only."
        )
    frame = load_cams_eac4_map_frame(csv_path, csv_mtime_ns)
    expected_rows = int(manifest.get("row_count", -1))
    if expected_rows <= 0 or len(frame) != expected_rows:
        raise ValueError(
            f"Source row-count mismatch: expected {expected_rows:,}, found {len(frame):,}."
        )
    if frame["governorate_code"].nunique() != 27:
        raise ValueError("Seasonal source must contain all 27 governorates.")
    if frame["local_date"].nunique() != int(manifest.get("unique_dates", -1)):
        raise ValueError("Source date count does not match its provenance manifest.")
    return frame, manifest


@st.cache_resource(
    ttl=3600,
    max_entries=1,
    show_spinner="Preparing cached seasonal CAMS analytics...",
)
def load_seasonal_dashboard_data(
    csv_path: str,
    csv_mtime_ns: int,
    manifest_path: str,
    manifest_mtime_ns: int,
) -> tuple[dict, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Compute the 2024–2025 seasonal aggregates once per published source version."""
    hourly, source_manifest = load_seasonal_source(
        csv_path, csv_mtime_ns, manifest_path, manifest_mtime_ns
    )
    daily = build_daily_governorate_profile(hourly)
    del hourly  # Release the large source frame after creating the compact daily data.
    if daily["governorate_code"].nunique() != 27:
        raise ValueError("The daily source does not contain all 27 governorates.")
    national_daily = build_national_daily_profile(daily)
    season_coverage = build_season_coverage(daily)
    # Cached dataframes are shared resources: page code below must use copies
    # whenever it needs to modify a dataframe.
    return source_manifest, daily, national_daily, season_coverage


def _season_color(value: float, lower: float, upper: float) -> list[int]:
    stops = [
        (0.0, (35, 139, 69)),
        (0.35, (173, 221, 142)),
        (0.60, (255, 230, 90)),
        (0.80, (244, 109, 67)),
        (1.0, (150, 40, 120)),
    ]
    ratio = (
        0.5 if upper <= lower else max(0.0, min(1.0, (value - lower) / (upper - lower)))
    )
    for index in range(len(stops) - 1):
        left_position, left_color = stops[index]
        right_position, right_color = stops[index + 1]
        if left_position <= ratio <= right_position:
            fraction = (ratio - left_position) / (right_position - left_position)
            return [
                int(
                    left_color[channel]
                    + (right_color[channel] - left_color[channel]) * fraction
                )
                for channel in range(3)
            ] + [190]
    return [150, 40, 120, 190]


st.set_page_config(
    page_title="Seasonal Air Quality Trends | EAQI",
    page_icon="🍃",
    layout="wide",
)

apply_branding()
page_header(
    "Seasonal PM2.5 Trends",
    "Explore CAMS EAC4 PM2.5 seasonal patterns across 2024–2025.",
    section="CLIMATE & SEASONAL INTELLIGENCE",
    badge="Research-Only Reanalysis",
    badge_type="research",
)
provenance_banner(
    "RESEARCH-ONLY REANALYSIS · NO GROUND-STATION VALIDATION CLAIM", "research"
)
st.info(
    "Research analytics only. Values are modeled CAMS EAC4 reanalysis estimates, "
    "not ground-station observations, official AQI measurements, forecasts or health alerts."
)
top_metadata(
    refresh="Research source artifact",
    timezone="Africa/Cairo",
    coverage="27 governorates · 2024–2025 daily profiles",
    data_type="CAMS EAC4 modeled reanalysis",
)

if not DATA_PATH.is_file() or not MANIFEST_PATH.is_file():
    st.error("The 2024–2025 CAMS EAC4 seasonal research dataset is not available.")
    st.caption(f"Expected data file: {DATA_PATH}")
    st.stop()

try:
    source_manifest, daily, national_daily, season_coverage = (
        load_seasonal_dashboard_data(
            str(DATA_PATH),
            DATA_PATH.stat().st_mtime_ns,
            str(MANIFEST_PATH),
            MANIFEST_PATH.stat().st_mtime_ns,
        )
    )
except Exception as exc:
    logger.error("Seasonal CAMS EAC4 analytics could not be prepared")
    st.error("The seasonal research dataset failed its validation checks.")
    safe_technical_details("Technical details", exc)
    st.stop()

governorates = (
    daily[["governorate_code", "governorate_name"]]
    .drop_duplicates()
    .sort_values("governorate_name")
)
governorate_labels = {
    str(row.governorate_code): str(row.governorate_name).strip()
    for row in governorates.itertuples(index=False)
}

filter_year, filter_season, filter_governorate = st.columns([1, 1.15, 1.8])
st.session_state.setdefault("season_selected_year", 2025)
st.session_state.setdefault("season_selected_season", "All Seasons")
st.session_state.setdefault("season_selected_governorate", NATIONAL_LABEL)
with filter_year:
    selected_year = st.selectbox(
        "Season Year", [2024, 2025], index=1, key="season_selected_year"
    )
with filter_season:
    selected_season = st.selectbox(
        "Season", ["All Seasons", *SEASON_ORDER], key="season_selected_season"
    )
with filter_governorate:
    selected_governorate = st.selectbox(
        "Geographic Scope",
        [NATIONAL_LABEL, *governorate_labels.keys()],
        format_func=lambda value: (
            value
            if value == NATIONAL_LABEL
            else governorate_labels.get(str(value), str(value))
        ),
        key="season_selected_governorate",
    )
reset_filters_button(
    {
        "season_selected_year": 2025,
        "season_selected_season": "All Seasons",
        "season_selected_governorate": NATIONAL_LABEL,
    },
    key="reset_season_filters",
)

is_national = selected_governorate == NATIONAL_LABEL
if is_national:
    analysis_daily = national_daily.copy()
    value_column = "pm25_mean"
    scope_caption = "Equal-weight mean across all 27 governorates on complete-coverage dates only; not population weighted."
else:
    analysis_daily = daily[
        daily["governorate_code"].astype(str) == str(selected_governorate)
    ].copy()
    analysis_daily = analysis_daily.rename(
        columns={"daily_mean_pm25_ug_m3": "pm25_mean"}
    )
    value_column = "pm25_mean"
    scope_caption = (
        "Governorate-level area-weighted CAMS EAC4 aggregation: "
        f"{governorate_labels.get(str(selected_governorate), str(selected_governorate))}."
    )

analysis_daily = analysis_daily[
    analysis_daily["season_year"] == int(selected_year)
].copy()
if selected_season != "All Seasons":
    analysis_daily = analysis_daily[analysis_daily["season"] == selected_season].copy()
if analysis_daily.empty:
    st.info("No daily records are available for this year and season selection.")
    st.stop()

coverage_year = season_coverage[
    season_coverage["season_year"] == int(selected_year)
].copy()
if selected_season != "All Seasons":
    coverage_year = coverage_year[coverage_year["season"] == selected_season]
expected_days = (
    int(coverage_year["days_expected"].sum()) if not coverage_year.empty else 0
)
complete_days = (
    int(coverage_year["complete_days"].sum()) if not coverage_year.empty else 0
)
coverage_pct = complete_days / expected_days * 100.0 if expected_days else 0.0
observed_days = int(analysis_daily["local_date"].nunique())
mean_pm25 = float(analysis_daily[value_column].mean())
peak_pm25 = float(analysis_daily[value_column].max())

st.caption(scope_caption)
if selected_season == "All Seasons":
    complete_seasons = int((coverage_year["coverage_status"] == "COMPLETE").sum())
    status_text = (
        f"{complete_seasons} of 4 seasons have complete calendar coverage "
        f"in season year {selected_year}."
    )
else:
    selected_coverage = coverage_year.iloc[0] if not coverage_year.empty else None
    status_text = (
        f"{selected_coverage['coverage_status']} coverage · "
        f"{int(selected_coverage['months_present'])}/3 months · "
        f"{int(selected_coverage['complete_days'])}/"
        f"{int(selected_coverage['days_expected'])} complete days."
        if selected_coverage is not None
        else "Coverage status is unavailable."
    )
if not coverage_year.empty and (coverage_year["coverage_status"] != "COMPLETE").any():
    st.info(
        f"{'Season year ' + str(selected_year) if selected_season == 'All Seasons' else season_label(selected_season, selected_year)}: "
        f"{status_text} Incomplete periods are marked and should not be compared as full-season samples."
    )
else:
    st.success(status_text)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Mean PM2.5", f"{mean_pm25:.2f} µg/m³")
k2.metric("Highest Daily Mean", f"{peak_pm25:.2f} µg/m³")
k3.metric("Days Included", f"{observed_days:,}")
k4.metric("Calendar Coverage", f"{coverage_pct:.1f}%")

if is_national:
    season_source = national_daily[
        national_daily["season_year"].isin([2024, 2025])
    ].copy()
    season_value_column = "pm25_mean"
else:
    season_source = daily[
        (daily["governorate_code"].astype(str) == str(selected_governorate))
        & daily["season_year"].isin([2024, 2025])
    ].copy()
    season_value_column = "daily_mean_pm25_ug_m3"

season_profile = season_source.groupby(["season_year", "season"], as_index=False).agg(
    seasonal_mean=(season_value_column, "mean"),
    highest_daily_mean=(season_value_column, "max"),
    days=("local_date", "nunique"),
)
season_profile["season"] = pd.Categorical(
    season_profile["season"], categories=SEASON_ORDER, ordered=True
)
season_profile = season_profile.sort_values(["season", "season_year"])

tab_overview, tab_governorates, tab_quality = st.tabs(
    ["Seasonal Overview", "Governorate Analysis", "Data Quality & Methodology"]
)

with tab_overview:
    st.subheader(f"Seasonal PM2.5 Profile — {selected_year}")
    selected_profile = season_profile[
        season_profile["season_year"] == int(selected_year)
    ].copy()
    if not selected_profile.empty:
        seasonal_chart = selected_profile.set_index("season")[["seasonal_mean"]]
        seasonal_chart.index = seasonal_chart.index.astype(str)
        selected_profile["season"] = selected_profile["season"].astype(str)
        seasonal_fig = px.bar(
            selected_profile,
            x="seasonal_mean",
            y="season",
            orientation="h",
            labels={"seasonal_mean": "Mean PM2.5 (µg/m³)", "season": "Season"},
        )
        seasonal_fig.update_layout(
            height=300,
            template="plotly_white",
            margin={"l": 100, "r": 25, "t": 35, "b": 55},
        )
        seasonal_fig.update_traces(
            marker_color="#087f8c",
            hovertemplate="<b>%{y}</b><br>%{x:.2f} µg/m³<extra></extra>",
        )
        st.plotly_chart(seasonal_fig, width="stretch")
        csv_download(
            selected_profile.rename(
                columns={"season": "Season", "seasonal_mean": "Mean PM2.5 (µg/m³)"}
            ),
            label="Download Seasonal Profile (CSV)",
            file_name=f"EAQI_seasonal_profile_{selected_year}.csv",
        )
    else:
        st.info("No seasonal profile is available for this selection.")

    st.subheader("Seasonal Comparison: 2024 vs 2025")
    compare = season_profile.pivot(
        index="season", columns="season_year", values="seasonal_mean"
    )
    compare.index = compare.index.astype(str)
    compare = compare.rename(columns={2024: "2024", 2025: "2025"})
    try:
        import plotly.express as px

        compare_long = compare.reset_index().melt(
            id_vars="season", var_name="Year", value_name="Mean PM2.5 (µg/m³)"
        )
        fig = px.bar(
            compare_long,
            x="season",
            y="Mean PM2.5 (µg/m³)",
            color="Year",
            barmode="group",
            text_auto=".1f",
            category_orders={"season": list(SEASON_ORDER)},
            color_discrete_map={"2024": "#eab308", "2025": "#0f9d78"},
            title="Seasonal Mean PM2.5 by Year",
        )
        fig.update_layout(
            height=390,
            xaxis_title="Season",
            yaxis_title="Mean PM2.5 (µg/m³)",
            legend_title="Year",
            margin=dict(l=20, r=20, t=65, b=20),
        )
        fig.update_traces(textposition="outside", cliponaxis=False)
        st.plotly_chart(fig, width="stretch")
    except ImportError:
        compare_reset = compare.reset_index()
        st.dataframe(compare_reset, width="stretch", hide_index=True)

    coverage_lookup = season_coverage.set_index(["season_year", "season"])
    comparison_rows = []
    for season in SEASON_ORDER:
        row = {"Season": season}
        for year in (2024, 2025):
            profile_row = season_profile[
                (season_profile["season_year"] == year)
                & (season_profile["season"].astype(str) == season)
            ]
            coverage_row = (
                coverage_lookup.loc[(year, season)]
                if (year, season) in coverage_lookup.index
                else None
            )
            row[f"{year} Mean PM2.5 (µg/m³)"] = (
                round(float(profile_row.iloc[0]["seasonal_mean"]), 2)
                if not profile_row.empty
                else None
            )
            row[f"{year} Coverage"] = (
                f"{int(coverage_row['months_present'])}/3 months · "
                f"{float(coverage_row['date_coverage_pct']):.1f}% days"
                if coverage_row is not None
                else "Unavailable"
            )
        comparison_rows.append(row)
    st.dataframe(pd.DataFrame(comparison_rows), width="stretch", hide_index=True)
    st.caption(
        "Winter 2025 represents December 2024–February 2025. Winter 2024 is partial because "
        "December 2023 is outside the available source period; the two winter bars are not equivalent full-season samples."
    )

    st.subheader("Monthly PM2.5 Pattern")
    month_source = analysis_daily.copy()
    month_source["month_start"] = (
        pd.to_datetime(month_source["local_date"]).dt.to_period("M").dt.to_timestamp()
    )
    monthly_profile = (
        month_source.groupby("month_start", as_index=False)
        .agg(
            mean_pm25=(value_column, "mean"),
            peak_daily_mean=(value_column, "max"),
        )
        .sort_values("month_start")
    )
    st.subheader("Monthly Mean PM2.5 Trend")
    fig = px.line(
        monthly_profile,
        x="month_start",
        y="mean_pm25",
        markers=True,
        labels={"month_start": "Month", "mean_pm25": "Mean PM2.5 (µg/m³)"},
    )
    fig.update_layout(height=280, template="plotly_white")
    fig.update_traces(
        line={"color": "#087f8c", "width": 3},
        hovertemplate="%{x|%b %Y}<br>%{y:.2f} µg/m³<extra></extra>",
    )
    st.plotly_chart(fig, width="stretch")
    monthly_display = monthly_profile.rename(
        columns={
            "month_start": "Month",
            "mean_pm25": "Mean PM2.5 (µg/m³)",
            "peak_daily_mean": "Highest Daily Mean (µg/m³)",
        }
    )
    st.dataframe(monthly_display, width="stretch", hide_index=True)
    csv_download(
        monthly_display,
        label="Download Monthly PM2.5 Trend (CSV)",
        file_name=f"EAQI_seasonal_monthly_{selected_year}.csv",
    )

    st.subheader("Daily Trend")
    daily_chart = analysis_daily.copy()
    daily_chart["local_date"] = pd.to_datetime(daily_chart["local_date"])
    fig = px.line(
        daily_chart,
        x="local_date",
        y=value_column,
        labels={"local_date": "Date", value_column: "Daily PM2.5 mean (µg/m³)"},
    )
    fig.update_layout(height=260, template="plotly_white")
    fig.update_traces(
        line={"color": "#087f8c", "width": 2},
        hovertemplate="%{x|%d %b %Y}<br>%{y:.2f} µg/m³<extra></extra>",
    )
    st.plotly_chart(fig, width="stretch")
    csv_download(
        daily_chart,
        label="Download Selected Daily Series (CSV)",
        file_name=f"EAQI_seasonal_daily_{selected_year}_{selected_season.lower().replace(' ', '_')}.csv",
    )

with tab_governorates:
    st.subheader("Governorate Ranking")
    ranking_source = daily[daily["season_year"] == int(selected_year)].copy()
    if selected_season != "All Seasons":
        ranking_source = ranking_source[ranking_source["season"] == selected_season]
    ranking = (
        ranking_source.groupby(["governorate_code", "governorate_name"], as_index=False)
        .agg(
            mean_pm25=("daily_mean_pm25_ug_m3", "mean"),
            peak_daily_mean=("daily_mean_pm25_ug_m3", "max"),
            days=("local_date", "nunique"),
        )
        .sort_values("mean_pm25", ascending=False)
    )
    if not ranking.empty:
        rank_plot = ranking.sort_values("mean_pm25", ascending=True)
        fig = px.bar(
            rank_plot,
            x="mean_pm25",
            y="governorate_name",
            orientation="h",
            color="mean_pm25",
            color_continuous_scale=["#48b6c4", "#087f8c", "#d49a32", "#d66a45"],
            labels={
                "mean_pm25": "Mean PM2.5 (µg/m³)",
                "governorate_name": "Governorate",
            },
        )
        fig.update_layout(
            height=620,
            template="plotly_white",
            margin={"l": 120, "r": 25, "t": 35, "b": 55},
        )
        fig.update_traces(hovertemplate="<b>%{y}</b><br>%{x:.2f} µg/m³<extra></extra>")
        st.plotly_chart(fig, width="stretch")
        display_ranking = ranking.rename(
            columns={
                "governorate_code": "Governorate Code",
                "governorate_name": "Governorate",
                "mean_pm25": "Mean PM2.5 (µg/m³)",
                "peak_daily_mean": "Highest Daily Mean (µg/m³)",
                "days": "Days Included",
            }
        )
        st.dataframe(display_ranking, width="stretch", hide_index=True)
        csv_download(
            display_ranking,
            label="Download Governorate Seasonal Ranking (CSV)",
            file_name=f"EAQI_governorate_seasonal_ranking_{selected_year}.csv",
        )

    st.subheader("Governorate PM2.5 Geographic Distribution")
    if GEO_PATH.is_file() and not ranking.empty:
        geo = json.loads(GEO_PATH.read_text(encoding="utf-8"))
        values = ranking["mean_pm25"].dropna()
        lower = float(values.min()) if not values.empty else 0.0
        upper = float(values.max()) if not values.empty else 1.0
        lookup = {
            str(row.governorate_code).zfill(2): row
            for row in ranking.itertuples(index=False)
        }
        features_by_color: dict[tuple[int, ...], list[dict]] = {}
        matched_codes = set()
        for feature in geo.get("features", []):
            properties = feature.setdefault("properties", {})
            code = str(properties.get("governorate_code", "")).strip().zfill(2)
            matched_codes.add(code)
            record = lookup.get(code)
            if record is None:
                color = [185, 190, 198, 150]
                properties["pm25_display"] = "No data"
                properties["days_included"] = 0
            else:
                color = _season_color(float(record.mean_pm25), lower, upper)
                properties["pm25_display"] = round(float(record.mean_pm25), 2)
                properties["days_included"] = int(record.days)
            properties["governorate_name_en"] = str(
                properties.get("governorate_name_en", code)
            ).strip()
            properties["fill_rgb"] = color
            features_by_color.setdefault(tuple(color), []).append(feature)

        if set(lookup) - matched_codes:
            st.error(
                "The CAPMAS boundary file is missing one or more governorate codes."
            )
        else:
            layers = [
                pdk.Layer(
                    "GeoJsonLayer",
                    id=f"seasonal-governorates-{index}",
                    data={"type": "FeatureCollection", "features": features},
                    pickable=True,
                    stroked=True,
                    filled=True,
                    extruded=False,
                    get_fill_color=list(rgba),
                    get_line_color=[65, 75, 85, 210],
                    line_width_min_pixels=1,
                    auto_highlight=True,
                )
                for index, (rgba, features) in enumerate(features_by_color.items())
            ]
            deck = pdk.Deck(
                layers=layers,
                initial_view_state=pdk.ViewState(
                    latitude=26.8, longitude=29.8, zoom=4.4, pitch=0, bearing=0
                ),
                map_style=None,
                tooltip={
                    "html": (
                        "<b>{governorate_name_en}</b><br/>"
                        "Mean PM2.5: {pm25_display} µg/m³<br/>"
                        "Days included: {days_included}"
                    ),
                    "style": {"backgroundColor": "white", "color": "#202124"},
                },
            )
            st.pydeck_chart(deck, width="stretch", height=560)
            st.caption(
                "Map coordinates: Longitude (°E) and Latitude (°N). Color represents mean PM2.5 concentration (µg/m³). "
                "Colors use a relative scale within the selected year/season for spatial comparison, not regulatory classification."
            )
    else:
        st.info(
            "The CAPMAS governorate-boundary file is unavailable; the ranking table remains available."
        )

with tab_quality:
    st.subheader("Seasonal Coverage Audit")
    coverage_display = coverage_year.rename(
        columns={
            "season_year": "Season Year",
            "season": "Season",
            "months_present": "Months Present",
            "months_expected": "Months Expected",
            "complete_days": "Complete Days",
            "days_observed": "Days Observed",
            "days_expected": "Days Expected",
            "date_coverage_pct": "Calendar-Day Coverage (%)",
            "coverage_status": "Status",
            "period_start": "Expected Start",
            "period_end": "Expected End",
        }
    )
    st.dataframe(coverage_display, width="stretch", hide_index=True)

    st.subheader("Source Provenance")
    st.write(
        {
            "provider": source_manifest.get("provider"),
            "dataset": "CAMS EAC4",
            "years": source_manifest.get("years"),
            "date_range": (
                source_manifest.get("date_start"),
                source_manifest.get("date_end"),
            ),
            "records": source_manifest.get("row_count"),
            "governorates": source_manifest.get("governorates"),
            "available_months": len(source_manifest.get("months_available", [])),
            "source_cadence": source_manifest.get("source_cadence"),
            "spatial_resolution_degrees": source_manifest.get(
                "spatial_resolution_degrees"
            ),
            "publication_status": source_manifest.get("status"),
        }
    )

    with st.expander("Methodology and Interpretation"):
        st.markdown(
            """
- **Winter:** December–February. December is attributed to the following season year.
- **Spring:** March–May.
- **Summer:** June–August.
- **Autumn:** September–November.
- Native 3-hourly CAMS EAC4 PM2.5 estimates are first averaged to a daily mean for each governorate.
- Seasonal governorate values are the mean of available daily governorate means.
- The Egypt series is an unweighted average across all 27 governorates on complete-coverage dates only; it is not population weighted.
- PM2.5 is reported in µg/m³. It is not converted to AQI or a health category.
- Winter 2024 is partial because December 2023 is not in the available dataset. Winter 2025 is complete and spans December 2024–February 2025.
- This research-stage extension is separate from the validated January 2024 CAMS EAC4 Gold consumer snapshot.
            """
        )
    with st.expander("Source Annual Audit Notes"):
        for item in source_manifest.get("source_summaries", []):
            st.markdown(f"**{item.get('year')}**")
            st.json(item)
        for limitation in source_manifest.get("limitations", []):
            st.caption(f"• {limitation}")

source_footer(
    "CAMS EAC4 research-stage 2024–2025 source",
    limitation="Modeled reanalysis estimates; not ground observations, official AQI, or health guidance.",
)
page_footer(
    "EAQI · CAMS EAC4 Seasonal Research Analytics · Africa/Cairo reporting time"
)
