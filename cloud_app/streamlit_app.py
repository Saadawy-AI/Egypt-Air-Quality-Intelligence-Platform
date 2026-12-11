"""Compatibility entrypoint preserving the existing Community Cloud app URL.

The dashboard implementation is maintained in streamlit_cloud/app.py and the
canonical source code remains in 09_Consumption/Streamlit. Keep this path stable
because the currently deployed Streamlit app was originally registered here.
"""
from __future__ import annotations

import runpy
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TARGET = REPO_ROOT / "streamlit_cloud" / "app.py"
runpy.run_path(str(TARGET), run_name="__main__")
