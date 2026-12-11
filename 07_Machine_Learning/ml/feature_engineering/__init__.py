"""Compatibility import namespace for canonical feature engineering."""

from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[2] / "Feature_Engineering")]
