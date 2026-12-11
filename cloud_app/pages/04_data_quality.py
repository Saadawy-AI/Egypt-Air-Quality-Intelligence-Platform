from __future__ import annotations

import json
import streamlit as st

from common import CROSS_SOURCE_KPIS, page_intro, render_footer

page_intro(
    "TRANSPARENCY & GOVERNANCE",
    "Data Quality & Source Coverage",
    "Review dataset readiness, source limitations, and the evidence boundaries behind the public analytics products.",
)

try:
    payload = json.loads(CROSS_SOURCE_KPIS.read_text(encoding="utf-8"))
    if payload.get("overall_readiness") != "CROSS_SOURCE_ANALYTICS_PARTIAL":
        raise ValueError("Unexpected cross-source readiness state.")
except Exception as exc:
    st.error("The cross-source quality summary could not be loaded.")
    st.caption(str(exc))
    st.stop()

openaq = payload.get("openaq_recent_station", {})
weather = payload.get("weather_reanalysis", {})
comparison = payload.get("cams_eac4_vs_openaq", {})
cams_global = payload.get("cams_global_monthly", {})

st.warning(
    f"Cross-source analytics status: {payload.get('overall_readiness', 'PARTIAL')}. "
    "This is an exploratory comparison, not a production-ready multi-source measurement network."
)
a, b, c, d = st.columns(4)
a.metric("OpenAQ station sensors", str(openaq.get("unique_sensors", "—")))
b.metric("Exact-time weather pairs", f"{weather.get('exact_timestamp_pairs', '—')}")
c.metric("CAMS EAC4 / OpenAQ pairs", f"{comparison.get('n_exact_timestamp_pairs', '—')}")
d.metric("CAMS Global governorates", str(cams_global.get("governorates", "—")))

st.markdown("### Known blockers and limitations")
for blocker in payload.get("blockers", []):
    st.markdown(f"- {blocker}")

st.markdown("### Interpretation boundaries")
st.markdown(
    """
    - OpenAQ coverage in this extract is limited to the sensor(s) recorded in the source summary; it is not a national monitoring network.
    - Exact-timestamp comparisons are restricted to the available overlap window and do not establish causality.
    - CAMS EAC4 and CAMS Global are modeled products. Model-to-station differences include spatial and temporal representativeness effects.
    - Correlations are descriptive QA evidence only; they are not causal or predictive claims.
    - A partial readiness label is retained rather than being promoted to a complete product.
    """
)

if comparison:
    with st.expander("CAMS EAC4 vs OpenAQ comparison metrics"):
        st.json({
            "n_exact_timestamp_pairs": comparison.get("n_exact_timestamp_pairs"),
            "pearson_r": comparison.get("pearson_r"),
            "spearman_rho": comparison.get("spearman_rho"),
            "mean_bias_cams_minus_openaq_ug_m3": comparison.get("mean_bias_cams_minus_openaq_ug_m3"),
            "mae_ug_m3": comparison.get("mae_ug_m3"),
            "rmse_ug_m3": comparison.get("rmse_ug_m3"),
            "spatial_comparison_caveat": comparison.get("spatial_comparison_caveat"),
        })
render_footer()
