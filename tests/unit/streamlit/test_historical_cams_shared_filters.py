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
    assert source.count('== selected_period_code') == 2


def test_research_map_provenance_qa_expander_is_not_rendered() -> None:
    source = PAGE_PATH.read_text(encoding="utf-8")
    assert "Research Map Provenance & QA Notes" not in source


def test_interactive_map_canvas_uses_compact_height() -> None:
    source = PAGE_PATH.read_text(encoding="utf-8")
    assert 'st.pydeck_chart(deck, width="stretch", height=400)' in source
