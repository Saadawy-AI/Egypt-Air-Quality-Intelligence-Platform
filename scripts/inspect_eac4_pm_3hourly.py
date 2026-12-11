from pathlib import Path
import pandas as pd

r = Path("data/staging/research")
for y in (2024, 2025):
    for f in (
        [
            "governorate_pm25_3hourly_all_months_leap_corrected.csv",
            "governorate_pm10_3hourly_all_months_leap_corrected.csv",
        ]
        if y == 2024
        else [
            "governorate_pm25_3hourly_all_months.csv",
            "governorate_pm10_3hourly_all_months.csv",
        ]
    ):
        p = (
            r / f"cams_eac4_full_year_{y}" / f
            if "pm25" in f
            else r / f"cams_eac4_pm10_full_year_{y}" / f
        )
        d = pd.read_csv(p)
        print("\n", p, d.shape, list(d.columns))
        print(d.head(2).to_string(index=False))
