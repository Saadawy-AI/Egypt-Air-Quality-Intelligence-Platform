"""Compatibility import namespace for ML evaluation monitoring."""

from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[2] / "Evaluation" / "monitoring")]
