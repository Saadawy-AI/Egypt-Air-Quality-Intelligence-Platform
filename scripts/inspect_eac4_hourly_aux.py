from pathlib import Path
import pandas as pd

r = Path("data/staging/research/cams_eac4_additional_governorate_aggregation_2024_2025")
for y in (2024, 2025):
    for f in (
        "single_governorate_3hourly.parquet",
        "gases_governorate_3hourly.parquet",
    ):
        p = r / str(y) / f
        d = pd.read_parquet(p)
        print(y, f, d.shape, list(d.columns))
        print(d.head(2).to_string(index=False)[:1800])
