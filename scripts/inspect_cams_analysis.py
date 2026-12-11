import xarray as xr
from pathlib import Path

p = Path("data/staging/research/cams_global_analysis_2026_pilot_20261116/data_sfc.nc")
with xr.open_dataset(p) as d:
    print(d)
