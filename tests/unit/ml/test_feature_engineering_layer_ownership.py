"""Architecture and compatibility contracts for the ML feature layer."""

import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
MODULES = (
    "multisource_asof_join",
    "build_eac4_research_feature_candidate",
)


@pytest.mark.parametrize("module_name", MODULES)
def test_feature_modules_have_canonical_layer_ownership_and_legacy_aliases(module_name):
    canonical = importlib.import_module(f"ml.feature_engineering.{module_name}")
    legacy = importlib.import_module(f"ml.evaluation.{module_name}")
    assert legacy is canonical
    assert Path(canonical.__file__).resolve().parent == (
        ROOT / "07_Machine_Learning" / "Feature_Engineering"
    )
