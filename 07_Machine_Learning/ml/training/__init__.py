"""Compatibility import namespace for the canonical training package."""

from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[2] / "Training")]
