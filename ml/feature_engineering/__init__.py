"""Compatibility import namespace for the reorganized ML feature layer."""

from pathlib import Path

__path__ = [
    str(
        Path(__file__).resolve().parents[2] / r"07_Machine_Learning/Feature_Engineering"
    )
]
