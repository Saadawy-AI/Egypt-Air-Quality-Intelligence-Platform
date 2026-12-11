"""Backward-compatible alias to the canonical feature-engineering module."""

from importlib import import_module as _import_module
import sys as _sys

_implementation = _import_module(
    "ml.feature_engineering.build_eac4_research_feature_candidate"
)
_sys.modules[__name__] = _implementation
