"""Compatibility launcher for the CAMS EAC4 analytics implementation."""

from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
IMPLEMENTATION = ROOT / "08_Analytics" / "Aggregations" / "run_cams_analytics.py"
runpy.run_path(str(IMPLEMENTATION), run_name="__main__")
