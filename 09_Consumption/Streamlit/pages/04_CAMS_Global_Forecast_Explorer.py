from __future__ import annotations

import importlib.util
import json
import os
import sys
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


# Load this helper from its exact sibling path under a unique module name.
# This avoids collisions with any unrelated/stale module named
# "research_forecast" that may already be present in Streamlit Cloud's
# long-lived Python process or site-packages.
_RESEARCH_FORECAST_PATH = Path(__file__).resolve().parents[1] / "research_forecast.py"
_RESEARCH_FORECAST_MODULE_NAME = "_eaqi_cams_research_forecast"
_RESEARCH_FORECAST_SPEC = importlib.util.spec_from_file_location(
    _RESEARCH_FORECAST_MODULE_NAME, _RESEARCH_FORECAST_PATH
)
if _RESEARCH_FORECAST_SPEC is None or _RESEARCH_FORECAST_SPEC.loader is None:
    raise ImportError(
        f"Cannot create an import loader for CAMS research helper: {_RESEARCH_FORECAST_PATH}"
    )

_research_forecast_module = importlib.util.module_from_spec(_RESEARCH_FORECAST_SPEC)
sys.modules[_RESEARCH_FORECAST_MODULE_NAME] = _research_forecast_module
try:
    _RESEARCH_FORECAST_SPEC.loader.exec_module(_research_forecast_module)
except Exception:
    sys.modules.pop(_RESEARCH_FORECAST_MODULE_NAME, None)
    raise

load_research_assets = _research_forecast_module.load_research_assets
predict_h48 = _research_forecast_module.predict_h48
sha256_file = _research_forecast_module.sha256_file
text_manifest_sha256_matches = _research_forecast_module.text_manifest_sha256_matches

MODEL_DIR = Path(os.getenv("EAQI_RESEARCH_MODEL_DIR", "/opt/eaqi-research-models"))
SAMPLES_PATH = Path(
    os.getenv(
        "EAQI_RESEARCH_SAMPLES_PATH",
        str(MODEL_DIR / "supervised_governorate_samples.csv"),
    )
)
SOURCE_MANIFEST_PATH = Path(
    os.getenv(
        "EAQI_RESEARCH_SOURCE_MANIFEST_PATH",
        "/opt/eaqi-research-source/manifest.json",
    )
)
EXTENSION_MODEL_DIR = Path(
    os.getenv(
        "EAQI_RESEARCH_EXTENSION_MODEL_DIR", "/opt/eaqi-research-extension-models"
    )
)
EXTENSION_SOURCE_MANIFEST_PATH = Path(
    os.getenv(
        "EAQI_RESEARCH_EXTENSION_SOURCE_MANIFEST_PATH",
        "/opt/eaqi-research-extension-source/manifest.json",
    )
)


def _asset_signature(paths: tuple[Path, ...]) -> tuple[tuple[str, int, int], ...]:
    signature = []
    for path in paths:
        try:
            stat = path.stat()
            signature.append((str(path), stat.st_size, stat.st_mtime_ns))
        except OSError:
            signature.append((str(path), -1, -1))
    return tuple(signature)


@st.cache_resource(
    ttl=300, show_spinner="Verifying research artifacts and loading models..."
)
def _cached_research_assets(
    model_dir_text: str,
    samples_path_text: str,
    source_manifest_text: str,
    signature: tuple[tuple[str, int, int], ...],
):
    del signature  # Cache key tracks bundle and source-manifest changes.
    return load_research_assets(
        Path(model_dir_text), Path(samples_path_text), Path(source_manifest_text)
    )


st.set_page_config(
    page_title="CAMS Global Forecast Explorer | EAQI",
    page_icon="🧪",
    layout="wide",
)
apply_branding()
page_header(
    "CAMS Model Research Explorer",
    "Explore archived CAMS-vintage research models and their +48h governorate predictions.",
    section="MODEL RESEARCH",
    badge="Research Only",
    badge_type="research",
)
provenance_banner("RESEARCH ONLY · NOT APPROVED · NOT FOR OPERATIONAL USE", "research")

st.info(
    "RESEARCH ONLY — these are not operational forecasts or air-quality alerts. "
    "The models learn to emulate CAMS outputs and are not trained or validated against independent ground-monitoring stations."
)

try:
    bundle_files = (
        MODEL_DIR / "MODEL_ARTIFACT_MANIFEST.json",
        MODEL_DIR / "research_model_summary.json",
        MODEL_DIR / "pm25_h48_research.joblib",
        MODEL_DIR / "pm10_h48_research.joblib",
        MODEL_DIR / "supervised_governorate_samples.csv",
        MODEL_DIR / "test_metrics.csv",
        MODEL_DIR / "test_predictions.csv",
        SOURCE_MANIFEST_PATH,
    )
    manifest, summary, cases, models, metrics, test_predictions = (
        _cached_research_assets(
            str(MODEL_DIR),
            str(SAMPLES_PATH),
            str(SOURCE_MANIFEST_PATH),
            _asset_signature(bundle_files),
        )
    )
except Exception as exc:
    st.error("Unable to load the research model bundle or pass its integrity checks.")
    safe_technical_details("Technical details", exc)
    st.stop()

st.success(
    f"Model and data artifacts verified — Cohort: {summary['cohort_id']} | "
    f"Source SHA-256: {manifest['source_manifest_sha256'][:16]}…"
)
st.caption(
    "Data source: CAMS Global Atmospheric Composition Forecasts | "
    "Period: 10–17 November 2026 | Initialization cycles: 00 and 12 UTC | "
    "Spatial coverage: 26 of 27 governorates; Damietta is excluded because no grid-cell center falls within its boundary."
)
top_metadata(
    refresh="Archived research cohort",
    timezone="UTC / Africa/Cairo",
    coverage="26 governorates · 10–17 Nov 2026",
    data_type="Research ML model vs persistence",
)

# This page deliberately browses archived forecast vintages; it does not call a live API.
cases = cases.copy()
cases["init_time_utc"] = pd.to_datetime(cases["init_time_utc"], utc=True)
cycle_options = sorted(cases["init_time_utc"].drop_duplicates().tolist())
cycle_labels = {
    value: f"{value.tz_convert('Africa/Cairo'):%Y-%m-%d %H:%M} Cairo "
    f"({value:%H:%M} UTC)"
    for value in cycle_options
}

st.subheader("Select an Archived CAMS Forecast Vintage")
left, middle, right = st.columns([1.2, 1, 1])
with left:
    selected_cycle = st.selectbox(
        "CAMS Initialization Time",
        cycle_options,
        format_func=lambda value: cycle_labels[value],
        key="cams_cycle",
    )
cycle_cases = cases[cases["init_time_utc"] == selected_cycle].copy()
governorates = sorted(cycle_cases["governorate"].astype(str).unique().tolist())
with middle:
    selected_governorate = st.selectbox(
        "Governorate", governorates, key="cams_governorate"
    )
reset_filters_button(
    {"cams_cycle": cycle_options[0], "cams_governorate": governorates[0]},
    key="reset_cams_forecast_filters",
)
selected = cycle_cases[cycle_cases["governorate"] == selected_governorate].iloc[0]

target_time = selected_cycle + pd.Timedelta(hours=48)
with right:
    st.metric(
        "Target Valid Time (+48h)",
        target_time.tz_convert("Africa/Cairo").strftime("%Y-%m-%d %H:%M"),
    )

st.divider()
st.subheader(f"Input Features — {selected_governorate}")
feature_cols = st.columns(4)
feature_cols[0].metric(
    "PM2.5 at Initialization", f"{selected['pm25_init_ug_m3']:.2f} µg/m³"
)
feature_cols[1].metric(
    "PM10 at Initialization", f"{selected['pm10_init_ug_m3']:.2f} µg/m³"
)
feature_cols[2].metric("Temperature", f"{selected['t2m_init_k']:.2f} K")
feature_cols[3].metric("Surface Pressure", f"{selected['sp_init_pa'] / 100:.1f} hPa")

predictions = predict_h48(models, selected)
st.subheader("+48h Comparison: Research ML vs Persistence Baseline")
st.caption(
    "Persistence assumes the concentration remains at its initialization level. ML outputs are research candidates only, "
    "and are not used for decisions or AQI classification."
)

p1, p2 = st.columns(2)
for column, pollutant, label in [
    (p1, "PM25", "PM2.5"),
    (p2, "PM10", "PM10"),
]:
    values = predictions[pollutant]
    delta = values["research_model_ug_m3"] - values["persistence_ug_m3"]
    column.metric(
        f"{label} — Research ML at +48h",
        f"{values['research_model_ug_m3']:.2f} µg/m³",
        f"{delta:+.2f} vs Persistence",
    )
    column.metric(
        f"{label} — Persistence baseline",
        f"{values['persistence_ug_m3']:.2f} µg/m³",
    )

st.info(
    "Research finding: only the +48h models passed the requirement to outperform Persistence on both MAE and RMSE "
    "on the held-out test set. This does not establish operational readiness; the pilot covers eight days "
    "and the final test contains only two days."
)

st.divider()
st.subheader("Held-out Test Performance — 16–17 November 2026")
display_metrics = metrics.rename(
    columns={
        "pollutant": "Pollutant",
        "horizon_hours": "Horizon (hours)",
        "selected_model": "Selected Model",
        "mae": "Model MAE",
        "rmse": "Model RMSE",
        "persistence_mae": "Persistence MAE",
        "persistence_rmse": "Persistence RMSE",
        "recommendation_status": "Research Decision",
    }
)
st.dataframe(
    display_metrics[
        [
            "Pollutant",
            "Horizon (hours)",
            "Selected Model",
            "Model MAE",
            "Model RMSE",
            "Persistence MAE",
            "Persistence RMSE",
            "Research Decision",
        ]
    ].round(3),
    width="stretch",
    hide_index=True,
)
csv_download(
    display_metrics,
    label="Download Held-Out Test Metrics (CSV)",
    file_name="EAQI_cams_research_test_metrics.csv",
)

st.divider()
st.subheader("Held-out Test Error by Governorate")
st.caption(
    "The following charts use the same held-out test rows. They are descriptive and are not independent validation against monitoring stations."
)
for pollutant, label in [("PM25", "PM2.5"), ("PM10", "PM10")]:
    pollutant_rows = test_predictions[test_predictions["pollutant"] == pollutant].copy()
    horizon = st.selectbox(
        f"Analysis Horizon — {label}",
        [24, 48],
        index=1,
        key=f"analysis_horizon_{pollutant}",
    )
    reset_filters_button(
        {f"analysis_horizon_{pollutant}": 48},
        key=f"reset_cams_horizon_{pollutant}",
    )
    horizon_rows = pollutant_rows[pollutant_rows["horizon_hours"] == horizon].copy()
    horizon_rows["ML absolute error"] = (
        horizon_rows["ml_prediction_ug_m3"] - horizon_rows["actual_cams_forecast_ug_m3"]
    ).abs()
    horizon_rows["Persistence absolute error"] = (
        horizon_rows["persistence_prediction_ug_m3"]
        - horizon_rows["actual_cams_forecast_ug_m3"]
    ).abs()
    governorate_errors = (
        horizon_rows.groupby("governorate", as_index=True)[
            ["ML absolute error", "Persistence absolute error"]
        ]
        .mean()
        .sort_values("ML absolute error", ascending=False)
    )
    st.markdown(
        f"**{label} — +{horizon}h: Mean Absolute Error by Governorate (µg/m³)**"
    )
    error_frame = governorate_errors.reset_index().melt(
        id_vars="governorate",
        var_name="Method",
        value_name="Mean Absolute Error (µg/m³)",
    )
    fig = px.bar(
        error_frame,
        x="Mean Absolute Error (µg/m³)",
        y="governorate",
        color="Method",
        barmode="group",
        orientation="h",
        color_discrete_map={
            "ML absolute error": "#087f8c",
            "Persistence absolute error": "#d49a32",
        },
    )
    fig.update_layout(
        height=620,
        template="plotly_white",
        margin={"l": 120, "r": 25, "t": 35, "b": 55},
    )
    st.plotly_chart(fig, width="stretch")
    st.dataframe(governorate_errors.round(2), width="stretch")

st.divider()
st.subheader("CAMS Extension Cohort — 18–25 November 2026")
try:
    extension_manifest_path = EXTENSION_MODEL_DIR / "MODEL_ARTIFACT_MANIFEST.json"
    extension_summary_path = EXTENSION_MODEL_DIR / "research_model_summary.json"
    if not extension_manifest_path.is_file() or not extension_summary_path.is_file():
        raise FileNotFoundError("Extension model manifest or summary is missing.")
    extension_manifest = json.loads(extension_manifest_path.read_text(encoding="utf-8"))
    extension_summary = json.loads(extension_summary_path.read_text(encoding="utf-8"))
    if not text_manifest_sha256_matches(
        EXTENSION_SOURCE_MANIFEST_PATH,
        extension_manifest.get("source_manifest_sha256", ""),
    ):
        raise ValueError("Extension source manifest checksum mismatch.")
    if extension_summary.get("source_manifest_sha256") != extension_manifest.get(
        "source_manifest_sha256"
    ):
        raise ValueError("Extension model/source cohort binding mismatch.")
    extension_entries = {
        Path(item["path"]).name: item for item in extension_manifest.get("files", [])
    }
    for filename in [
        "test_metrics.csv",
        "test_governorate_metrics.csv",
        "research_model_summary.json",
    ]:
        artifact = EXTENSION_MODEL_DIR / filename
        expected = extension_entries.get(filename)
        if expected is None or not artifact.is_file():
            raise FileNotFoundError(f"Extension artifact is missing: {filename}")
        if (
            artifact.stat().st_size != int(expected["bytes"])
            or sha256_file(artifact) != expected["sha256"]
        ):
            raise ValueError(f"Extension artifact integrity check failed: {filename}")
    extension_metrics = pd.read_csv(EXTENSION_MODEL_DIR / "test_metrics.csv")
    st.success(
        f"Extension cohort verified — {extension_summary['cohort_id']} | "
        f"Source SHA-256: {extension_manifest['source_manifest_sha256'][:16]}…"
    )
    extension_display = extension_metrics.rename(
        columns={
            "pollutant": "Pollutant",
            "horizon_hours": "Horizon (hours)",
            "selected_model": "Selected Model",
            "mae": "MAE",
            "rmse": "RMSE",
            "r2": "R²",
            "bias": "Bias",
            "persistence_mae": "Persistence MAE",
            "persistence_rmse": "Persistence RMSE",
            "recommendation_status": "Research Recommendation",
        }
    )
    st.dataframe(extension_display.round(3), width="stretch", hide_index=True)
    st.caption(
        "Extension findings: PM2.5 +48h and PM10 +24h/+48h remain research candidates; "
        "Persistence is preferred for PM2.5 +24h. The held-out test spans only two days, "
        "and the targets are CAMS outputs rather than independent station measurements."
    )
except Exception as exc:
    st.info("Unable to load the CAMS extension results or pass their integrity checks.")
    safe_technical_details("Technical details", exc)

st.markdown(
    """
    **Why does the +24-hour recommendation differ by pollutant?**
    In the initial pilot, Persistence performed better overall under the joint MAE-and-RMSE criterion. In the extension cohort, PM10 +24h outperformed Persistence on both metrics, while PM2.5 +24h showed a trade-off; Persistence therefore remains preferred for PM2.5 +24h.

    **Interpretation Limits**
    - These outputs emulate CAMS and are not independent pollution measurements.
    - No calibration or independent validation against ground-monitoring stations is included.
    - Damietta is excluded, and spatial coverage varies substantially across governorates.
    - The model does not calculate AQI or issue health categories or alerts.
    - There is no Model Registry or Delta Gold deployment and no scheduled inference.
    """
)
source_footer(
    "CAMS Global archived forecast vintages + verified research artifacts",
    limitation="Research emulation only; not operational, not station-validated, and not approved for health decisions.",
)
