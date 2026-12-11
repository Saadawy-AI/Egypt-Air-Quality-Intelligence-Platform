import pandas as pd
from pathlib import Path

p = Path(
    "data/processed/ml_multisource_v4/eac4_reanalysis_3hourly_fused_research_matrix.parquet"
)
d = pd.read_parquet(p)
print("shape", d.shape)
for c in [
    "target_pm25_reanalysis_ug_m3",
    "target_pm10_reanalysis_ug_m3",
    "pm1",
    "t2m",
    "d2m",
    "u10",
    "v10",
    "msl",
    "aod550",
    "duaod550",
    "co",
    "no2",
    "no",
    "go3",
    "so2",
]:
    print(c, "missing", int(d[c].isna().sum()), "finite", int(d[c].notna().sum()))
print(
    "gov",
    d.governorate_code.nunique(),
    "time",
    d.valid_time_utc.nunique(),
    "range",
    d.valid_time_utc.min(),
    d.valid_time_utc.max(),
)
print("duplicates", d.duplicated(["valid_time_utc", "governorate_code"]).sum())
