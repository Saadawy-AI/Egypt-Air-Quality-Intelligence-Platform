"""Streamlit Cloud wrapper for the canonical 04_CAMS_Global_Forecast_Explorer.py page."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STREAMLIT_SOURCE = REPO_ROOT / "09_Consumption" / "Streamlit"
ML_SOURCE = REPO_ROOT / "07_Machine_Learning"
for candidate in (str(STREAMLIT_SOURCE), str(ML_SOURCE)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

runpy.run_path(str(STREAMLIT_SOURCE / "pages" / "04_CAMS_Global_Forecast_Explorer.py"), run_name="__main__")
