"""Compatibility wrapper retaining the original Community Cloud page path."""
from __future__ import annotations

import runpy
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TARGET = REPO_ROOT / "streamlit_cloud" / "pages" / "03_Published_AI_Air_Quality_Forecast.py"
runpy.run_path(str(TARGET), run_name="__main__")
