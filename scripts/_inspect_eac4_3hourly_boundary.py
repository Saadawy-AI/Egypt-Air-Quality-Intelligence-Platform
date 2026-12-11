from pathlib import Path
import pandas as pd

root = Path(__file__).resolve().parents[1]
r = root / "data/staging/research"
for folder, prefix in [
    ("cams_eac4_full_year_2024", "pm25"),
    ("cams_eac4_pm10_full_year_2024", "pm10"),
    ("cams_eac4_full_year_2025", "pm25"),
    ("cams_eac4_pm10_full_year_2025", "pm10"),
]:
    p = r / folder / f"governorate_{prefix}_3hourly_all_months.csv"
    df = pd.read_csv(p)
    print("\\n", folder, p.name, "rows", len(df), "cols", df.columns.tolist())
    # inspect temporal keys and relevant boundary timestamps
    timecols = [
        c for c in df.columns if any(k in c.lower() for k in ["time", "date", "valid"])
    ]
    print("timecols", timecols)
    mask = False
    for c in timecols:
        vals = df[c].astype(str)
        hit = vals.str.contains("2024-12-31|2025-01-01", regex=True)
        mask = hit if isinstance(mask, bool) else (mask | hit)
    sub = df[mask].copy() if not isinstance(mask, bool) else df.iloc[0:0]
    print("boundary rows", len(sub), "sample", sub.head(12).to_string(index=False))
