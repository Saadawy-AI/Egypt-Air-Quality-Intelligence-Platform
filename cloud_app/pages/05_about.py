from __future__ import annotations

import streamlit as st

from common import render_footer

st.markdown('<div class="eyebrow">THE PLATFORM</div>', unsafe_allow_html=True)
st.title("Egypt Air Quality Intelligence")
st.markdown(
    '<p class="page-description">An end-to-end data engineering and analytics platform for traceable air-quality information across Egypt.</p>',
    unsafe_allow_html=True,
)

st.markdown("### From source data to decision-ready analytics")
st.markdown(
    """
    EAQI brings together provider ingestion, data validation, event transport, distributed processing,
    a medallion lakehouse, workflow orchestration, and consumer dashboards.

    The public Streamlit deployment is intentionally **read-only**. It serves versioned, validated
    datasets committed to the project repository. It does not connect to the private workstation,
    Docker network, Airflow control plane, Databricks workspace, or operational PostgreSQL database.
    """
)

st.markdown("### Platform architecture")
st.code(
    "External providers → Python ingestion → Event Hubs / Kafka → Databricks + PySpark\n"
    "→ Delta Lake (Bronze / Silver / Gold) → validated snapshots → Streamlit",
    language="text",
)

st.markdown("### Technology")
cols = st.columns(4)
for col, title, detail in zip(
    cols,
    ["Ingestion", "Processing", "Orchestration", "Consumption"],
    ["Python · REST APIs", "PySpark · Databricks · Delta Lake", "Apache Airflow", "Streamlit · Plotly"],
):
    with col:
        st.markdown(f"**{title}**")
        st.caption(detail)

st.markdown("### Important interpretation notes")
st.markdown(
    """
    - Provider AQI values and CAMS concentrations are model-derived products, not regulatory-certified ground observations.
    - The public five-day AI forecast is not included in this deployment because its research model bundle and run artifacts are tied to the private research runtime. It remains experimental and is not an approved operational forecast.
    - Platform Operations and administrative controls are intentionally excluded from the public app.
    - Snapshot timestamps and source caveats are displayed on the relevant pages.
    """
)

st.markdown("### Project links")
st.markdown(
    """
    - [GitHub repository](https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform)
    - [Developer portfolio](https://saadawy-portfolio.vercel.app)
    - [LinkedIn](https://www.linkedin.com/in/muhammad-saadawy)
    """
)
render_footer()
