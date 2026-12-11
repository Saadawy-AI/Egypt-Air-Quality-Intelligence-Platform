from pathlib import Path
import pandas as pd

root = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
expected = pd.date_range(
    "2024-01-01", "2025-01-01", freq="3h", inclusive="left", tz="UTC"
)
for folder, poll in [
    ("cams_eac4_full_year_2024", "pm25"),
    ("cams_eac4_pm10_full_year_2024", "pm10"),
]:
    base = root / "data/staging/research" / folder
    print(
        "DIR",
        folder,
        sorted(x.name for x in base.iterdir()) if base.exists() else "MISSING",
    )
    p = base / f"governorate_{poll}_3hourly_all_months.csv"
    if p.exists():
        df = pd.read_csv(p, usecols=["valid_time", "governorate_code"])
        df["valid_time"] = pd.to_datetime(df.valid_time, utc=True)
        ts = pd.DatetimeIndex(sorted(df.valid_time.unique()))
        missing = expected.difference(ts)
        print(
            "SOURCE",
            poll,
            "rows",
            len(df),
            "govs",
            df.governorate_code.nunique(),
            "timestamps",
            len(ts),
            "expected",
            len(expected),
            "missing",
            len(missing),
            "missing_utc",
            [str(x) for x in missing],
        )
    else:
        print("SOURCE", poll, "aggregated hourly CSV not yet present")
gas = root / "data/staging/research/cams_eac4_additional_gases_annual_2025"
print("GAS_2025", sorted(x.name for x in gas.iterdir()) if gas.exists() else "MISSING")
