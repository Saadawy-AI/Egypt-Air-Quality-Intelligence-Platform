"""Compatibility package forwarding to the reorganized ML layer."""

from pathlib import Path

__path__ = [
    str(
        Path(__file__).resolve().parents[2]
        / r"07_Machine_Learning/Evaluation/monitoring"
    )
]
