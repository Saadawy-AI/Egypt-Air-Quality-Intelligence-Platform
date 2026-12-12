"""Shared visual system for the Egypt Air Quality Intelligence dashboards."""

from __future__ import annotations

import streamlit as st
import html


_CSS = """
<style>

:root {
    --eaqi-ink: #14243b;
    --eaqi-muted: #66758a;
    --eaqi-teal: #087f8c;
    --eaqi-teal-dark: #06616b;
    --eaqi-cyan: #48b6c4;
    --eaqi-line: #e3eaf1;
    --eaqi-surface: #ffffff;
    --eaqi-background: #f4f7fb;
}

html, body, [class*="css"] {
    font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    color: var(--eaqi-ink);
}
[data-testid="stAppViewContainer"] {
    background:
        radial-gradient(circle at 88% 0%, rgba(72,182,196,.09), transparent 26rem),
        var(--eaqi-background);
}
[data-testid="stHeader"] {
    background: rgba(244,247,251,.86);
}
[data-testid="stMainBlockContainer"] {
    max-width: 1480px;
    padding-top: 2.2rem;
    padding-bottom: 3.5rem;
}
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #12243a 0%, #172f49 58%, #123c4b 100%);
    border-right: 1px solid rgba(255,255,255,.08);
}
[data-testid="stSidebar"] * {
    color: #eaf3f8 !important;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
    color: #b8c8d6 !important;
}
[data-testid="stSidebar"] [data-testid="stSidebarNav"] {
    padding-top: .6rem;
}
.eaqi-topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    padding: .2rem 0 .85rem;
    margin-bottom: 1.25rem;
    border-bottom: 1px solid var(--eaqi-line);
    color: #728196;
    font-size: .68rem;
    font-weight: 750;
    letter-spacing: .13em;
    text-transform: uppercase;
}
.eaqi-topbar strong {
    color: var(--eaqi-teal-dark);
    font-size: .78rem;
    letter-spacing: .08em;
}
.eaqi-brand {
    padding: 1.1rem 1rem 1.25rem;
    margin: .2rem 0 1.1rem;
    border: 1px solid rgba(255,255,255,.12);
    border-radius: 18px;
    background: linear-gradient(135deg, rgba(72,182,196,.2), rgba(255,255,255,.035));
}
.eaqi-brand-mark {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 42px;
    height: 42px;
    border-radius: 13px;
    color: #fff;
    font-size: 1rem;
    font-weight: 800;
    letter-spacing: .04em;
    background: linear-gradient(135deg, #0b8794, #54bdc9);
    box-shadow: 0 8px 22px rgba(3,20,33,.24);
}
.eaqi-brand-name {
    margin-top: .75rem;
    font-size: .98rem;
    line-height: 1.25;
    font-weight: 800;
    letter-spacing: .025em;
    color: #fff;
}
.eaqi-brand-subtitle {
    margin-top: .35rem;
    font-size: .69rem;
    line-height: 1.5;
    letter-spacing: .12em;
    text-transform: uppercase;
    color: #a9c1d0;
}
h1, h2, h3 {
    color: var(--eaqi-ink);
    letter-spacing: -.035em;
}
h1 {
    font-size: clamp(1.8rem, 3vw, 2.55rem) !important;
    font-weight: 800 !important;
    line-height: 1.15 !important;
}
h2 {
    font-size: 1.42rem !important;
    font-weight: 750 !important;
}
h3 {
    font-size: 1.08rem !important;
    font-weight: 700 !important;
}
[data-testid="stCaptionContainer"] {
    color: var(--eaqi-muted);
    font-size: .88rem;
}
[data-testid="stMetric"] {
    background: var(--eaqi-surface);
    border: 1px solid var(--eaqi-line);
    border-radius: 16px;
    padding: 1rem 1.1rem;
    box-shadow: 0 5px 18px rgba(25,49,76,.045);
}
[data-testid="stMetricLabel"] {
    color: var(--eaqi-muted);
    font-weight: 600;
}
[data-testid="stMetricValue"] {
    color: var(--eaqi-ink);
    font-weight: 800;
    letter-spacing: -.04em;
}
[data-testid="stAlert"] {
    border-radius: 14px;
    border-width: 1px;
}
[data-testid="stDataFrame"], [data-testid="stTable"] {
    border: 1px solid var(--eaqi-line);
    border-radius: 14px;
    overflow: hidden;
    background: #fff;
}
[data-testid="stTabs"] [role="tab"] {
    font-weight: 650;
}
[data-testid="stTabs"] [aria-selected="true"] {
    color: var(--eaqi-teal-dark) !important;
}
button[kind="primary"], [data-testid="stBaseButton-primary"] {
    background: linear-gradient(120deg, #087f8c, #0a6576);
    border: 0;
    border-radius: 10px;
    font-weight: 700;
}
button[kind="secondary"], [data-testid="stBaseButton-secondary"] {
    border-radius: 10px;
    border-color: #ccd8e3;
}
[data-testid="stExpander"] {
    border: 1px solid var(--eaqi-line);
    border-radius: 14px;
    background: rgba(255,255,255,.72);
}
hr {
    border-color: var(--eaqi-line);
    margin-top: 1.5rem;
    margin-bottom: 1.5rem;
}
.eaqi-kicker {
    color: var(--eaqi-teal-dark);
    text-transform: uppercase;
    letter-spacing: .16em;
    font-weight: 800;
    font-size: .68rem;
    margin-bottom: .35rem;
}
.eaqi-status-row {
    display: flex;
    flex-wrap: wrap;
    gap: .45rem;
    margin: .15rem 0 .75rem;
}
.eaqi-badge {
    display: inline-flex;
    align-items: center;
    min-height: 28px;
    padding: .28rem .68rem;
    border-radius: 999px;
    font-size: .72rem;
    font-weight: 800;
    letter-spacing: .02em;
    border: 1px solid transparent;
}
.eaqi-badge.validated { background: #e8f5f2; color: #087f68; border-color: #b9ddd4; }
.eaqi-badge.model { background: #edf3f8; color: #254b70; border-color: #cad8e6; }
.eaqi-badge.research { background: #fff4dc; color: #8a5a12; border-color: #ecd49a; }
.eaqi-badge.unavailable { background: #fbeaea; color: #9b3d3d; border-color: #eac0c0; }
.eaqi-provenance {
    display: flex;
    align-items: center;
    gap: .55rem;
    margin: .5rem 0 .9rem;
    padding: .72rem .85rem;
    border-radius: 12px;
    border: 1px solid var(--eaqi-line);
    background: #fff;
    font-size: .78rem;
    font-weight: 750;
}
.eaqi-provenance.validated { border-left: 5px solid #087f68; color: #087f68; background: #eef8f5; }
.eaqi-provenance.research { border-left: 5px solid #d49a32; color: #7a5010; background: #fff7e6; }
.eaqi-provenance.model { border-left: 5px solid #087f8c; color: #254b70; background: #eef4f8; }
.eaqi-provenance.unavailable { border-left: 5px solid #9b3d3d; color: #7a2e2e; background: #fdf0f0; }
.eaqi-meta {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: .55rem;
    margin: .25rem 0 1rem;
}
.eaqi-meta-item {
    min-height: 58px;
    padding: .65rem .75rem;
    background: rgba(255,255,255,.78);
    border: 1px solid var(--eaqi-line);
    border-radius: 12px;
}
.eaqi-meta-item span {
    display: block;
    color: var(--eaqi-muted);
    font-size: .65rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: .08em;
}
.eaqi-meta-item strong {
    display: block;
    margin-top: .25rem;
    color: var(--eaqi-ink);
    font-size: .82rem;
    line-height: 1.25;
}
.eaqi-footer {
    margin-top: 2.5rem;
    padding: 1rem 0 .25rem;
    border-top: 1px solid var(--eaqi-line);
    color: #7a899b;
    font-size: .76rem;
}
@media (max-width: 768px) {
    [data-testid="stMainBlockContainer"] {
        padding-left: 1rem;
        padding-right: 1rem;
        padding-top: 1.2rem;
    }
    [data-testid="stMetric"] {
        padding: .8rem;
    }
    .eaqi-meta { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .eaqi-topbar span:last-child { display: none; }
}
@media (max-width: 375px), (max-width: 768px) {
    [data-testid="stHorizontalBlock"] {
        flex-direction: column;
        align-items: stretch;
        gap: .55rem;
    }
    [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        width: 100% !important;
        flex: 1 1 100% !important;
    }
    [data-testid="stMetric"] {
        min-width: 100%;
    }
    [data-testid="stTabs"] [role="tab"] {
        padding-left: .55rem;
        padding-right: .55rem;
        font-size: .78rem;
    }
    .eaqi-meta {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .eaqi-meta-item {
        min-height: 52px;
        padding: .55rem;
    }
    .js-plotly-plot {
        max-width: 100%;
    }
}
@media (max-width: 375px) {
    [data-testid="stMainBlockContainer"] {
        padding-left: .65rem;
        padding-right: .65rem;
    }
    h1 { font-size: 1.55rem !important; }
    h2 { font-size: 1.22rem !important; }
    .eaqi-meta { grid-template-columns: 1fr; }
    .eaqi-topbar { font-size: .62rem; }
    [data-testid="stCaptionContainer"] {
        line-height: 1.35;
    }
}
</style>
"""


def apply_branding() -> None:
    """Apply the shared EAQI visual system and sidebar identity."""
    st.markdown(_CSS, unsafe_allow_html=True)
    st.markdown(
        """
        <div class="eaqi-topbar">
          <span><strong>EAQI</strong> &nbsp; Egypt Air Quality Intelligence</span>
          <span>Air Quality & Analytics · Cairo, Egypt</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.sidebar.markdown(
        """
        <div class="eaqi-brand">
          <div class="eaqi-brand-mark">EAQI</div>
          <div class="eaqi-brand-name">Egypt Air Quality<br>Intelligence</div>
          <div class="eaqi-brand-subtitle">Data · Analytics · Forecasting</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def page_header(
    title: str,
    subtitle: str,
    *,
    section: str = "AIR QUALITY INTELLIGENCE",
    badge: str | None = None,
    badge_type: str = "model",
) -> None:
    """Render a compact, consistent page introduction."""
    st.markdown(f'<div class="eaqi-kicker">{section}</div>', unsafe_allow_html=True)
    st.title(title)
    if badge:
        status_badge(badge, badge_type)
    if subtitle:
        st.caption(subtitle)


def status_badge(label: str, kind: str = "model") -> None:
    """Render a compact status label using the EAQI visual vocabulary."""
    allowed = {"validated", "model", "research", "unavailable"}
    kind = kind if kind in allowed else "model"
    st.markdown(
        f'<div class="eaqi-status-row"><span class="eaqi-badge {kind}">'
        f"{html.escape(label)}</span></div>",
        unsafe_allow_html=True,
    )


def provenance_banner(label: str, kind: str = "model") -> None:
    """Render a persistent, high-contrast provenance block for mixed-source pages."""
    allowed = {"validated", "model", "research", "unavailable"}
    kind = kind if kind in allowed else "model"
    st.markdown(
        f'<div class="eaqi-provenance {kind}">{html.escape(label)}</div>',
        unsafe_allow_html=True,
    )


def _apply_widget_defaults(defaults: dict[str, object]) -> None:
    """Apply widget defaults in a Streamlit callback before the next script run."""
    for widget_key, value in defaults.items():
        st.session_state[widget_key] = value


def reset_filters_button(
    defaults: dict[str, object], *, key: str = "reset_filters"
) -> None:
    """Reset named widget keys to documented defaults and rerun the page."""
    st.button(
        "Reset filters",
        key=key,
        type="secondary",
        on_click=_apply_widget_defaults,
        args=(defaults,),
    )


def top_metadata(
    *,
    refresh: str = "Not recorded",
    timezone: str = "Africa/Cairo",
    coverage: str = "See page coverage",
    data_type: str = "Model / analytics",
) -> None:
    """Render consistent refresh, timezone, coverage, and data-type metadata."""
    items = (
        ("Refresh", refresh),
        ("Timezone", timezone),
        ("Coverage", coverage),
        ("Data type", data_type),
    )
    cards = "".join(
        f'<div class="eaqi-meta-item"><span>{html.escape(label)}</span>'
        f"<strong>{html.escape(str(value))}</strong></div>"
        for label, value in items
    )
    st.markdown(f'<div class="eaqi-meta">{cards}</div>', unsafe_allow_html=True)


def source_footer(
    source: str,
    *,
    limitation: str = "Model-derived outputs are not ground-station observations or regulatory measurements.",
) -> None:
    """Render a concise provenance and limitation footer."""
    st.markdown(
        '<div class="eaqi-footer">'
        f"<strong>Source:</strong> {html.escape(source)}<br>"
        f"<strong>Limitation:</strong> {html.escape(limitation)}"
        "</div>",
        unsafe_allow_html=True,
    )


def safe_technical_details(summary: str, error: object) -> None:
    """Expose a sanitized technical exception only behind a user-facing details block."""
    message = str(error).strip()
    if not message:
        message = "Technical details are not available."
    with st.expander(summary, expanded=False):
        st.code(message[:1200], language="text")


def csv_download(
    frame,
    *,
    label: str,
    file_name: str,
) -> None:
    """Render a consistent UTF-8 CSV download for a pandas-compatible frame."""
    st.download_button(
        label,
        data=frame.to_csv(index=False).encode("utf-8-sig"),
        file_name=file_name,
        mime="text/csv",
        key=f"download_{file_name}",
    )


def page_footer(
    note: str = "Egypt Air Quality Intelligence Platform · Africa/Cairo reporting time",
) -> None:
    """Render the standard product footer."""
    st.markdown(f'<div class="eaqi-footer">{note}</div>', unsafe_allow_html=True)
