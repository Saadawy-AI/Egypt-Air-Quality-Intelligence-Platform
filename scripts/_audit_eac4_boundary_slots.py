from pathlib import Path
import pandas as pd

root = Path(__file__).resolve().parents[1]
r = root / "data/staging/research"
for name, prefix in [
    ("cams_eac4_full_year_2024", "pm25"),
    ("cams_eac4_full_year_2025", "pm25"),
    ("cams_eac4_pm10_full_year_2024", "pm10"),
    ("cams_eac4_pm10_full_year_2025", "pm10"),
]:
    f = r / name / f"governorate_{prefix}_3hourly_all_months.csv"
    d = pd.read_csv(f)
    d["valid_time"] = pd.to_datetime(d.valid_time, utc=True)
    q = d[
        d.valid_time.isin(
            pd.to_datetime(
                [
                    "2024-12-31T18:00:00Z",
                    "2024-12-31T21:00:00Z",
                    "2025-01-01T00:00:00Z",
                    "2025-01-01T03:00:00Z",
                ],
                utc=True,
            )
        )
    ]
    print(
        "\\n",
        name,
        "selected",
        len(q),
        "time counts",
        q.groupby("valid_time").size().to_dict(),
    )
    print(
        q[q.governorate_code.astype(str).isin(["1", "11", "35"])][
            [
                "valid_time",
                "governorate_code",
                "spatial_coverage_ratio",
                f"{prefix}_ug_m3",
                "source_month",
                "local_time",
                "local_date",
                "local_hour",
            ]
        ].to_string(index=False)
    )
