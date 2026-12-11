"""Compatibility import namespace for canonical dataset contracts."""

from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[2] / "Datasets" / "contracts")]
