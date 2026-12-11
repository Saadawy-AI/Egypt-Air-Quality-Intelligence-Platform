"""Compatibility launcher for the CAMS EAC4 analytics implementation."""

from pathlib import Path
import runpy

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
IMPLEMENTATION = ROOT / "08_Analytics" / "Aggregations" / "run_cams_analytics.py"
runpy.run_path(str(IMPLEMENTATION), run_name="__main__")
