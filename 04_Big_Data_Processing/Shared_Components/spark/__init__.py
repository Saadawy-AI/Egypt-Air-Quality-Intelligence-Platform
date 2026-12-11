"""Unified Spark import namespace, physically owned by Shared_Components."""

from pathlib import Path

_PROCESSING_ROOT = Path(__file__).resolve().parents[2]
__path__ = [
    str(_PROCESSING_ROOT / "Bronze"),
    str(_PROCESSING_ROOT / "Silver"),
    str(_PROCESSING_ROOT / "DWH"),
    str(_PROCESSING_ROOT / "Shared_Components" / "spark"),
    str(_PROCESSING_ROOT / "Shared_Components" / "spark_jobs"),
]
