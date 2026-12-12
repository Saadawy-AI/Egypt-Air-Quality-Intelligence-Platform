"""Regression checks for the single shared filter row in Historical CAMS EAC4."""

from __future__ import annotations

import ast
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
PAGE_PATH = (
    REPO_ROOT
    / "09_Consumption"
    / "Streamlit"
    / "pages"
    / "05_Historical_CAMS_EAC4_Analysis.py"
)


def test_governorate_and_local_period_are_selected_once() -> None:
    source = PAGE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    selectbox_labels = [
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "st"
        and node.func.attr == "selectbox"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    ]

    assert selectbox_labels.count("Select Governorate") == 1
    assert selectbox_labels.count("Local 8-hour Period") == 1


def test_shared_period_filters_both_map_and_governorate_deep_dive() -> None:
    source = PAGE_PATH.read_text(encoding="utf-8")
    assert source.count("== selected_period_code") == 2


def test_research_map_provenance_qa_expander_is_not_rendered() -> None:
    source = PAGE_PATH.read_text(encoding="utf-8")
    assert "Research Map Provenance & QA Notes" not in source


def test_interactive_map_canvas_uses_compact_height() -> None:
    source = PAGE_PATH.read_text(encoding="utf-8")
    assert 'st.pydeck_chart(deck, width="stretch", height=133)' in source


def test_eda_histogram_names_its_interval_column_for_plotly() -> None:
    source = PAGE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    assert 'rename_axis("Concentration bin")' in source
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "reset_index"
        and any(
            keyword.arg == "name"
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value == "Frequency"
            for keyword in node.keywords
        )
        for node in ast.walk(tree)
    )
    assert 'columns={"index": "Concentration bin"}' not in source


def test_eda_descriptive_statistics_render_explicit_statistic_and_value_columns() -> (
    None
):
    source = PAGE_PATH.read_text(encoding="utf-8")
    assert '.reset_index(name="PM2.5 (µg/m³)")' in source
    assert "st.table(_desc)" in source
    assert "No valid PM2.5 observations are available" in source


def test_eda_iqr_outliers_are_calculated_within_each_governorate() -> None:
    source = PAGE_PATH.read_text(encoding="utf-8")
    assert 'groupby("governorate_code")' in source
    assert "Governorate-level IQR flags" in source
    assert "Global IQR flags" not in source
    assert "st.table(_qa_summary)" in source
    assert (
        "st.write("
        not in source[
            source.index("with eda_tabs[3]:") : source.index("with eda_tabs[4]:")
        ]
    )
