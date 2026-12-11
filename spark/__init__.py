"""Compatibility namespace for Spark modules during the v2 migration."""

from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
__path__ = [
    str(_ROOT / "04_Big_Data_Processing" / "Bronze"),
    str(_ROOT / "04_Big_Data_Processing" / "Silver"),
    str(_ROOT / "04_Big_Data_Processing" / "DWH"),
    str(_ROOT / "04_Big_Data_Processing" / "Shared_Components" / "spark"),
    str(_ROOT / "04_Big_Data_Processing" / "Shared_Components" / "spark_jobs"),
]
