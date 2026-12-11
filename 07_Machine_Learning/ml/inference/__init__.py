"""Compatibility import namespace for the canonical inference package."""

from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[2] / "Inference")]
