from __future__ import annotations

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
    provenance_banner,
    reset_filters_button,
    safe_technical_details,
    source_footer,
    top_metadata,
)
from research_daily_forecast import (
    PERIOD_ORDER,
    load_daily_research_forecast,
    load_period_research_forecast,
)

LOGGER = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FORECAST_DIR = REPO_ROOT / "06_Lakehouse_Storage" / "Forecasts_Data" / "current"
DEFAULT_DATA_PATH = (
    DEFAULT_FORECAST_DIR / "current_eaqi_daily_pm25_pm10_aqi_5day_all_governorates.csv"
)
DEFAULT_MANIFEST_PATH = DEFAULT_FORECAST_DIR / "run_manifest.json"
LEGACY_DATA_PATH = Path(
    "/opt/eaqi-research-current/"
    "current_eaqi_daily_pm25_pm10_aqi_5day_all_governorates.csv"
)
DATA_PATH = Path(os.getenv("EAQI_RESEARCH_DAILY_FORECAST_PATH", str(DEFAULT_DATA_PATH)))
MANIFEST_PATH = Path(
    os.getenv(
        "EAQI_RESEARCH_DAILY_MANIFEST_PATH",
        str(DATA_PATH.with_name("run_manifest.json")),
    )
)
PERIOD_FILENAME = "current_eaqi_period_pm25_pm10_5day_predictions.csv"
XLSX_PATH = DATA_PATH.with_suffix(".xlsx")
MODEL_DIAGNOSTICS_PATH = (
    Path(__file__).resolve().parent.parent / "five_day_model_diagnostics.json"
)

PERIOD_LABELS = {
    "morning": "Morning · 06:00–12:00",
    "midday": "Midday · 12:00–18:00",
    "evening_night": "Evening / Night · 18:00–06:00",
}
POLLUTANT_LABELS = {"PM25": "PM2.5", "PM10": "PM10"}
DAILY_COLUMNS = {
    "PM25_daily_mean_24h_ug_m3": "PM2.5 daily mean",
    "PM10_daily_mean_24h_ug_m3": "PM10 daily mean",
}


def _forecast_candidates() -> tuple[tuple[Path, Path], ...]:
    """Return configured, repository-packaged, then legacy forecast locations."""
    candidates = (
        (DATA_PATH, MANIFEST_PATH),
        (DEFAULT_DATA_PATH, DEFAULT_MANIFEST_PATH),
        (LEGACY_DATA_PATH, LEGACY_DATA_PATH.with_name("run_manifest.json")),
    )
    unique: list[tuple[Path, Path]] = []
    seen: set[tuple[str, str]] = set()
    for daily_path, manifest_path in candidates:
        key = (str(daily_path).casefold(), str(manifest_path).casefold())
        if key not in seen:
            seen.add(key)
            unique.append((daily_path, manifest_path))
    return tuple(unique)


def _signature_paths(candidates: tuple[tuple[Path, Path], ...]) -> tuple[Path, ...]:
    paths: list[Path] = []
    for daily_path, manifest_path in candidates:
        period_path = daily_path.with_name(PERIOD_FILENAME)
        paths.extend(
            (
                daily_path,
                manifest_path,
                manifest_path.with_name("run_manifest.sha256"),
                period_path,
                period_path.with_suffix(period_path.suffix + ".sha256"),
            )
        )
    return tuple(paths)


def _file_signature(paths: tuple[Path, ...]) -> tuple[tuple[str, int, int], ...]:
    signature = []
    for path in paths:
        try:
            stat = path.stat()
            signature.append((str(path), stat.st_size, stat.st_mtime_ns))
        except OSError:
            signature.append((str(path), -1, -1))
    return tuple(signature)


@st.cache_data(ttl=300, show_spinner="Loading and validating the five-day forecast...")
def _load_batch(
    candidates: tuple[tuple[str, str], ...],
    signature: tuple[tuple[str, int, int], ...],
):
    del signature
    failures: list[str] = []
    complete_candidates = 0
    for daily_text, manifest_text in candidates:
        daily_path = Path(daily_text)
        manifest_path = Path(manifest_text)
        period_path = daily_path.with_name(PERIOD_FILENAME)
        required_files = (
            daily_path,
            manifest_path,
            manifest_path.with_name("run_manifest.sha256"),
            period_path,
            period_path.with_suffix(period_path.suffix + ".sha256"),
        )
        missing = [str(path) for path in required_files if not path.is_file()]
        if missing:
            failures.append(
                f"{daily_path}: missing required artifact(s): {', '.join(missing)}"
            )
            continue

        complete_candidates += 1
        try:
            daily_frame, run_manifest = load_daily_research_forecast(
                daily_path, manifest_path
            )
            period_frame, _ = load_period_research_forecast(
                period_path, daily_path, manifest_path
            )
            return (
                daily_frame,
                run_manifest,
                period_frame,
                str(daily_path),
                str(manifest_path),
            )
        except Exception as exc:
            failures.append(f"{daily_path}: {type(exc).__name__}: {exc}")

    details = " | ".join(failures)
    if complete_candidates == 0:
        raise FileNotFoundError(
            "No complete five-day forecast artifact bundle was found. " + details
        )
    raise ValueError(
        "No available five-day forecast bundle passed integrity and data-quality "
        f"validation. {details}"
    )


@st.cache_data
def _load_model_diagnostics(path_text: str, modified_ns: int):
    del modified_ns
    path = Path(path_text)
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _display_date(value: object) -> str:
    return pd.Timestamp(value).strftime("%A, %d %B %Y")


st.set_page_config(
    page_title="Five-Day AI Air Quality Forecast | EAQI",
    page_icon="🌫️",
    layout="wide",
)
apply_branding()
page_header(
    "Experimental Five-Day PM2.5/PM10",
    "Governorate-level research concentration outlook refreshed from the latest available forecast cycle.",
    section="RESEARCH FORECAST",
    badge="Experimental · Not Approved",
    badge_type="research",
)
provenance_banner("RESEARCH FORECAST · EXPERIMENTAL · NOT APPROVED", "research")
st.caption(
    "Model status: Experimental. The model estimates CAMS EAC4 model-derived concentrations using NOAA GFS weather inputs; "
    "it has not been validated against ground-station measurements or approved for official reporting or health alerts. "
    "The provider's original publication time for the selected weather cycle is not yet independently verified."
)

try:
    candidates = _forecast_candidates()
    candidate_text = tuple(
        (str(daily_path), str(manifest_path))
        for daily_path, manifest_path in candidates
    )
    signatures = _file_signature(_signature_paths(candidates))
    daily, manifest, periods, resolved_daily_path, resolved_manifest_path = _load_batch(
        candidate_text, signatures
    )
    DATA_PATH = Path(resolved_daily_path)
    MANIFEST_PATH = Path(resolved_manifest_path)
    XLSX_PATH = DATA_PATH.with_suffix(".xlsx")
    if DATA_PATH != candidates[0][0]:
        LOGGER.warning(
            "Configured five-day forecast path %s was unavailable or invalid; "
            "the dashboard loaded the validated fallback bundle at %s.",
            candidates[0][0],
            DATA_PATH,
        )
except FileNotFoundError as exc:
    LOGGER.warning("Five-day research forecast artifacts are unavailable: %s", exc)
    st.info(
        "A complete five-day forecast batch is not currently available. "
        "The page will populate automatically after the next successful publication."
    )
    st.stop()
except Exception as exc:
    LOGGER.exception("All five-day forecast artifact bundles failed validation.")
    st.error(
        "The latest forecast could not pass its integrity and data-quality checks. "
        "The dashboard has withheld the affected data."
    )
    safe_technical_details("Technical details", exc)
    st.stop()

for frame in (daily, periods):
    frame["governorate_name"] = frame["governorate_name"].astype("string").str.strip()

origin = pd.Timestamp(manifest["forecast_origin_utc"])
generated = pd.Timestamp(manifest["generated_at_utc"])
forecast_dates = sorted(daily["forecast_date"].unique().tolist())

overview = st.columns(4)
overview[0].metric("Governorates", f"{daily['governorate_name'].nunique()} / 27")
overview[1].metric("Forecast Horizon", f"{daily['forecast_date'].nunique()} days")
overview[2].metric("Forecast Values", f"{len(periods):,}")
overview[3].metric("Pollutants", "PM2.5 + PM10")

st.caption(
    f"Forecast cycle: {origin:%d %b %Y, %H:%M} UTC  ·  "
    f"Last generated: {generated:%d %b %Y, %H:%M} UTC  ·  "
    f"Reporting timezone: {manifest.get('timezone', 'Africa/Cairo')}"
)
top_metadata(
    refresh=f"{generated:%d %b %Y, %H:%M} UTC",
    timezone=manifest.get("timezone", "Africa/Cairo"),
    coverage="26 governorates × 5 dates × 3 periods × PM2.5/PM10",
    data_type="Experimental modeled concentration",
)
st.caption(
    "Coverage: 26 governorates × 5 dates × 3 daily periods × 2 pollutants. "
    "Damietta is not included because the current spatial workflow has not qualified coverage there."
)

st.divider()
st.subheader("Explore the Forecast")
governorates = sorted(daily["governorate_name"].unique().tolist())
dates = [str(value) for value in forecast_dates]
forecast_governorate_default = "Minya" if "Minya" in governorates else governorates[0]
forecast_date_default = dates[0]
forecast_period_default = PERIOD_ORDER[0]
for key, value in (
    ("forecast_governorate", forecast_governorate_default),
    ("forecast_date", forecast_date_default),
    ("forecast_period", forecast_period_default),
):
    st.session_state.setdefault(key, value)
select_a, select_b, select_c = st.columns([1.3, 1, 1.3])
with select_a:
    selected_governorate = st.selectbox(
        "Governorate",
        governorates,
        key="forecast_governorate",
    )
with select_b:
    selected_date = st.selectbox(
        "Forecast date",
        dates,
        format_func=_display_date,
        key="forecast_date",
    )
with select_c:
    selected_period = st.selectbox(
        "Daily period",
        PERIOD_ORDER,
        format_func=lambda value: PERIOD_LABELS[value],
        key="forecast_period",
    )
reset_filters_button(
    {
        "forecast_governorate": forecast_governorate_default,
        "forecast_date": forecast_date_default,
        "forecast_period": forecast_period_default,
    },
    key="reset_forecast_filters",
)

selected_period_rows = periods[
    (periods["governorate_name"] == selected_governorate)
    & (periods["forecast_date"].astype(str) == selected_date)
    & (periods["period"] == selected_period)
].copy()
selected_values = selected_period_rows.set_index("pollutant")["prediction_ug_m3"]
if len(selected_period_rows) != 2 or set(selected_period_rows["pollutant"]) != {
    "PM25",
    "PM10",
}:
    st.error(
        "Both PM2.5 and PM10 values are required for this selection; incomplete results are withheld."
    )
    st.stop()

st.subheader(f"{selected_governorate} · {_display_date(selected_date)}")
st.caption(f"Selected period: {PERIOD_LABELS[selected_period]}")
pm_cards = st.columns(2)
pm_cards[0].metric("PM2.5 concentration", f"{selected_values['PM25']:.1f} µg/m³")
pm_cards[1].metric("PM10 concentration", f"{selected_values['PM10']:.1f} µg/m³")
st.caption(
    "Values above are forecast period-average concentrations. They are not AQI values or direct sensor readings."
)

st.divider()
daily_selected = daily[daily["governorate_name"] == selected_governorate].copy()
daily_selected = daily_selected.sort_values("forecast_date")
selected_daily_row = daily_selected[
    daily_selected["forecast_date"].astype(str) == selected_date
]
if selected_daily_row.empty:
    st.error("No daily PM2.5 / PM10 summary is available for the selected date.")
    st.stop()
selected_daily = selected_daily_row.iloc[0]

st.subheader("24-Hour Outlook")
daily_cards = st.columns(2)
daily_cards[0].metric(
    "PM2.5 · Daily mean",
    f"{float(selected_daily['PM25_daily_mean_24h_ug_m3']):.1f} µg/m³",
)
daily_cards[1].metric(
    "PM10 · Daily mean",
    f"{float(selected_daily['PM10_daily_mean_24h_ug_m3']):.1f} µg/m³",
)
daily_chart = daily_selected.set_index("forecast_date")[
    ["PM25_daily_mean_24h_ug_m3", "PM10_daily_mean_24h_ug_m3"]
].rename(columns=DAILY_COLUMNS)
daily_long = daily_chart.reset_index().melt(
    id_vars="forecast_date", var_name="Pollutant", value_name="Concentration (µg/m³)"
)
fig = px.line(
    daily_long,
    x="forecast_date",
    y="Concentration (µg/m³)",
    color="Pollutant",
    markers=True,
    color_discrete_map={"PM2.5 daily mean": "#087f8c", "PM10 daily mean": "#d49a32"},
)
fig.update_layout(height=340, template="plotly_white", hovermode="x unified")
fig.update_traces(hovertemplate="%{x}<br>%{y:.2f} µg/m³<extra>%{fullData.name}</extra>")
st.plotly_chart(fig, width="stretch")
csv_download(
    daily_selected,
    label="Download Daily Outlook (CSV)",
    file_name=f"EAQI_{selected_governorate}_5day_daily.csv",
)
st.dataframe(
    daily_selected[["forecast_date", *DAILY_COLUMNS]]
    .rename(columns={"forecast_date": "Forecast date", **DAILY_COLUMNS})
    .round(2),
    width="stretch",
    hide_index=True,
)

st.divider()
st.subheader("Intra-Day Forecast Pattern")
governorate_periods = periods[periods["governorate_name"] == selected_governorate]
pattern_tabs = st.tabs(["PM2.5", "PM10"])
for tab, pollutant in zip(pattern_tabs, ("PM25", "PM10")):
    with tab:
        pollutant_pattern = (
            governorate_periods[governorate_periods["pollutant"] == pollutant]
            .pivot(index="forecast_date", columns="period", values="prediction_ug_m3")
            .reindex(columns=PERIOD_ORDER)
        )
        pollutant_pattern.columns = [
            PERIOD_LABELS[item] for item in pollutant_pattern.columns
        ]
        pattern_long = pollutant_pattern.reset_index().melt(
            id_vars="forecast_date",
            var_name="Period",
            value_name="Concentration (µg/m³)",
        )
        pattern_long["forecast_date"] = pd.to_datetime(
            pattern_long["forecast_date"], errors="coerce"
        )
        pattern_fig = px.line(
            pattern_long,
            x="forecast_date",
            y="Concentration (µg/m³)",
            color="Period",
            markers=True,
            title=f"{pollutant} intra-day pattern",
            color_discrete_map={
                PERIOD_LABELS[item]: "#087f8c" if item == PERIOD_ORDER[0] else "#d49a32"
                for item in PERIOD_ORDER
            },
        )
        pattern_fig.update_layout(
            height=300, template="plotly_white", hovermode="x unified"
        )
        pattern_fig.update_traces(
            hovertemplate="%{x|%d %b}<br>%{y:.2f} µg/m³<extra>%{fullData.name}</extra>"
        )
        st.plotly_chart(pattern_fig, width="stretch")
        csv_download(
            pattern_long,
            label=f"Download {pollutant} Intra-Day Pattern (CSV)",
            file_name=f"EAQI_{selected_governorate}_intra_day_{pollutant}.csv",
        )

st.divider()
st.subheader("Compare Egyptian Governorates")
comparison = (
    periods[
        (periods["forecast_date"].astype(str) == selected_date)
        & (periods["period"] == selected_period)
    ]
    .pivot(
        index=["governorate_code", "governorate_name"],
        columns="pollutant",
        values="prediction_ug_m3",
    )
    .reset_index()
)
comparison_tabs = st.tabs(["PM2.5 ranking", "PM10 ranking"])
for tab, pollutant, label in zip(comparison_tabs, ("PM25", "PM10"), ("PM2.5", "PM10")):
    with tab:
        ranked = comparison.sort_values(pollutant, ascending=False).copy()
        ranked = ranked.sort_values(pollutant, ascending=True)
        fig = px.bar(
            ranked,
            x=pollutant,
            y="governorate_name",
            orientation="h",
            color=pollutant,
            color_continuous_scale=["#48b6c4", "#087f8c", "#d49a32"],
            labels={pollutant: f"{label} (µg/m³)", "governorate_name": "Governorate"},
        )
        fig.update_layout(
            height=720,
            template="plotly_white",
            margin={"l": 120, "r": 25, "t": 35, "b": 55},
        )
        fig.update_traces(hovertemplate="<b>%{y}</b><br>%{x:.2f} µg/m³<extra></extra>")
        st.plotly_chart(fig, width="stretch")
        st.dataframe(
            ranked[["governorate_name", pollutant]]
            .rename(
                columns={
                    "governorate_name": "Governorate",
                    pollutant: f"{label} (µg/m³)",
                }
            )
            .round(2),
            width="stretch",
            hide_index=True,
        )
        csv_download(
            ranked[["governorate_name", pollutant]]
            .rename(
                columns={
                    "governorate_name": "Governorate",
                    pollutant: f"{label} (µg/m³)",
                }
            )
            .round(2),
            label=f"Download {label} Governorate Ranking (CSV)",
            file_name=f"EAQI_governorate_ranking_{pollutant}_{selected_date}_{selected_period}.csv",
        )

st.divider()
st.subheader("ML Model Performance")
diagnostics = _load_model_diagnostics(
    str(MODEL_DIAGNOSTICS_PATH),
    MODEL_DIAGNOSTICS_PATH.stat().st_mtime_ns if MODEL_DIAGNOSTICS_PATH.exists() else 0,
)
model_metrics = diagnostics.get("holdout_metrics", {})
if model_metrics:
    metric_rows = []
    for pollutant, label in (("PM25", "PM2.5"), ("PM10", "PM10")):
        values = model_metrics.get(pollutant, {})
        if not values:
            continue
        model_mae = float(values["mae"])
        baseline_mae = float(values["baseline_mae"])
        metric_rows.append(
            {
                "Pollutant": label,
                "Test samples": int(values["rows"]),
                "Model MAE (µg/m³)": model_mae,
                "Baseline MAE (µg/m³)": baseline_mae,
                "MAE improvement vs baseline": f"{(1 - model_mae / baseline_mae) * 100:.1f}%",
                "RMSE (µg/m³)": float(values["rmse"]),
                "R²": float(values["r2"]),
            }
        )
    st.dataframe(pd.DataFrame(metric_rows).round(3), width="stretch", hide_index=True)
    st.caption(
        "Evaluation uses a held-out comparison against CAMS EAC4 model-derived targets, not measurements from regulatory or ground-monitoring stations. "
        "These scores describe agreement with the modeled target and must not be interpreted as station-level forecast accuracy."
    )

    feature_tabs = st.tabs(["PM2.5 drivers", "PM10 drivers"])
    for tab, pollutant in zip(feature_tabs, ("PM25", "PM10")):
        with tab:
            importance = diagnostics.get("feature_importance", {}).get(pollutant, [])
            if importance:
                importance_frame = pd.DataFrame(importance)
                importance_frame = importance_frame.sort_values(
                    "importance", ascending=True
                )
                importance_fig = px.bar(
                    importance_frame,
                    x="importance",
                    y="feature",
                    orientation="h",
                    labels={"importance": "Feature importance", "feature": "Feature"},
                )
                importance_fig.update_layout(
                    height=420,
                    template="plotly_white",
                    margin={"l": 160, "r": 20, "t": 35, "b": 55},
                )
                importance_fig.update_traces(
                    hovertemplate="<b>%{y}</b><br>%{x:.4f}<extra></extra>",
                    marker_color="#087f8c",
                )
                st.plotly_chart(importance_fig, width="stretch")
                csv_download(
                    importance_frame.rename(
                        columns={"feature": "Feature", "importance": "Importance"}
                    ),
                    label=f"Download {pollutant} Feature Importance (CSV)",
                    file_name=f"EAQI_feature_importance_{pollutant}.csv",
                )
                st.caption(
                    "CatBoost feature-importance scores indicate model reliance, not causal effects."
                )
else:
    st.info("Model evaluation details are not present in the dashboard package.")

with st.expander("Forecast Details & Data Lineage"):
    st.write(
        {
            "Forecast batch": manifest.get("forecast_batch_id", "Not recorded"),
            "Model bundle": manifest.get("model_bundle_id", "Not recorded"),
            "Forecast origin (UTC)": origin.isoformat(),
            "Generated at (UTC)": generated.isoformat(),
            "Forecast dates": dates,
            "Pollutants": ["PM2.5", "PM10"],
            "Daily periods": [PERIOD_LABELS[item] for item in PERIOD_ORDER],
            "Included governorates": daily["governorate_name"].nunique(),
        }
    )
    lineage_display = selected_period_rows[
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
    ].copy()
    lineage_display["prediction_semantics"] = (
        "CAMS EAC4 model-derived target; not a ground-station observation"
    )
    st.dataframe(
        lineage_display.rename(columns={"prediction_ug_m3": "Prediction (µg/m³)"}),
        width="stretch",
        hide_index=True,
    )
    release_gates = manifest.get("release_gates", {})
    source_metadata = manifest.get("source", {})
    publication_status = pd.DataFrame(
        [
            {
                "Check": "Production approval",
                "Status": "Approved"
                if release_gates.get("production_release_approved") is True
                else "Not approved",
            },
            {
                "Check": "Operational forecast eligibility",
                "Status": "Eligible"
                if release_gates.get("operational_forecast_eligible") is True
                else "Not eligible",
            },
            {
                "Check": "Weather provider availability",
                "Status": "Verified"
                if source_metadata.get("provider_availability_verified") is True
                else "Not verified",
            },
            {
                "Check": "Official Egyptian AQI",
                "Status": "Approved"
                if release_gates.get("official_egypt_aqi") is True
                else "Not approved",
            },
        ]
    )
    st.subheader("Publication & Use Status")
    st.dataframe(publication_status, width="stretch", hide_index=True)

st.divider()
st.subheader("Download Forecast Data")
download_a, download_b, download_c = st.columns(3)
with download_a:
    st.download_button(
        "All 780 period predictions · CSV",
        data=periods.to_csv(index=False).encode("utf-8-sig"),
        file_name="EAQI_five_day_period_predictions.csv",
        mime="text/csv",
    )
with download_b:
    st.download_button(
        "Daily PM2.5 + PM10 · CSV",
        data=daily.to_csv(index=False).encode("utf-8-sig"),
        file_name="EAQI_five_day_daily_pm_summary.csv",
        mime="text/csv",
    )
with download_c:
    if XLSX_PATH.is_file():
        st.download_button(
            "Daily summary · Excel",
            data=XLSX_PATH.read_bytes(),
            file_name="EAQI_five_day_daily_pm_summary.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        st.caption("Excel export is not available for this batch.")

st.caption(
    "PM2.5 and PM10 are shown as concentration estimates in µg/m³. "
    "This page does not convert period means into official AQI categories or health alerts."
)
source_footer(
    "CAMS EAC4 research targets + NOAA GFS weather inputs",
    limitation="Experimental model output; not independently validated against ground stations and not approved for health decisions.",
)
