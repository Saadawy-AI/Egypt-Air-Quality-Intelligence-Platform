from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="Egypt Air Quality Intelligence",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');
    :root {
      --eaqi-ink: #14243b;
      --eaqi-muted: #64748b;
      --eaqi-teal: #087f8c;
      --eaqi-border: #e5edf2;
    }
    html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
    [data-testid="stAppViewContainer"] {
      background: radial-gradient(circle at 85% 0%, rgba(8,127,140,.08), transparent 28rem), #f4f7fb;
    }
    [data-testid="stMainBlockContainer"] { max-width: 1440px; padding-top: 2rem; }
    [data-testid="stSidebar"] {
      background: linear-gradient(180deg, #10263b 0%, #17374b 100%);
      border-right: 1px solid rgba(255,255,255,.08);
    }
    [data-testid="stSidebar"] * { color: #edf6fa; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color: #b8cbd6; }
    h1, h2, h3 { color: var(--eaqi-ink); letter-spacing: -.035em; }
    h1 { font-weight: 800 !important; }
    .eyebrow {
      color: #087f8c; font-size: .72rem; font-weight: 800;
      letter-spacing: .16em; text-transform: uppercase; margin-bottom: .4rem;
    }
    .page-description { color: #64748b; font-size: 1.02rem; margin-top: -.35rem; }
    .eaqi-sidebar-brand {
      border: 1px solid rgba(255,255,255,.13); border-radius: 16px;
      padding: 1rem; margin: .2rem 0 1.2rem;
      background: linear-gradient(135deg, rgba(72,182,196,.2), rgba(255,255,255,.035));
    }
    .eaqi-mark {
      display: inline-flex; align-items: center; justify-content: center;
      width: 42px; height: 42px; border-radius: 13px;
      background: linear-gradient(135deg, #087f8c, #55bdc7);
      color: white; font-weight: 900; letter-spacing: .04em;
    }
    .eaqi-brand-title { color: white; font-weight: 800; margin-top: .7rem; line-height: 1.2; }
    .eaqi-brand-sub { color: #a9c2d0; font-size: .68rem; letter-spacing: .13em; margin-top: .3rem; }
    div[data-testid="stMetric"] {
      background: white; border: 1px solid var(--eaqi-border);
      border-radius: 14px; padding: 1rem 1.1rem;
      box-shadow: 0 4px 16px rgba(20,36,59,.035);
    }
    div[data-testid="stMetricLabel"] { color: #64748b; }
    div[data-testid="stMetricValue"] { color: #14243b; font-weight: 800; }
    div[data-testid="stAlert"] { border-radius: 12px; }
    .eaqi-footer {
      display:flex; justify-content:space-between; gap:1rem; flex-wrap:wrap;
      border-top:1px solid #e5edf2; margin-top:2.5rem; padding-top:1rem;
      color:#718096; font-size:.68rem; letter-spacing:.08em;
    }
    .eaqi-footer span:first-child { color:#087f8c; font-weight:800; }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown(
        """
        <div class="eaqi-sidebar-brand">
          <div class="eaqi-mark">EAQI</div>
          <div class="eaqi-brand-title">Egypt Air Quality<br>Intelligence</div>
          <div class="eaqi-brand-sub">DATA · ANALYTICS · INSIGHT</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("A public, read-only view of validated air-quality datasets.")
    st.markdown("---")
    st.markdown("**Platform**")
    st.markdown("• 27 governorates")
    st.markdown("• Africa/Cairo reporting")
    st.markdown("• Traceable model sources")
    st.markdown("---")
    st.markdown("[Source code ↗](https://github.com/Saadawy-AI/Egypt-Air-Quality-Intelligence-Platform)")
    st.markdown("[Portfolio ↗](https://saadawy-portfolio.vercel.app)")
    st.caption("Snapshots refresh when updated datasets are published to GitHub.")

pages = [
    st.Page("pages/01_national_aqi.py", title="National AQI Monitor", icon="🌍", default=True),
    st.Page("pages/02_governorate_ranking.py", title="Governorate PM2.5 Ranking", icon="📊"),
    st.Page("pages/03_historical_eac4.py", title="Historical CAMS EAC4", icon="🗂️"),
    st.Page("pages/04_data_quality.py", title="Data Quality & Sources", icon="🧪"),
    st.Page("pages/05_about.py", title="About the Platform", icon="ℹ️"),
]
navigation = st.navigation({"EXPLORE": pages})
navigation.run()
