"""Backward-compatible alias to the canonical feature-engineering module."""

from importlib import import_module as _import_module
import sys as _sys

_implementation = _import_module("ml.feature_engineering.multisource_asof_join")
_sys.modules[__name__] = _implementation
