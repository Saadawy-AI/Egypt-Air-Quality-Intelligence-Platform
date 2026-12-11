from pathlib import Path
import pandas as pd

root = Path(__file__).resolve().parents[1]
r = root / "data/staging/research"
for name in [
    "cams_eac4_full_year_2024",
    "cams_eac4_pm10_full_year_2024",
    "cams_eac4_full_year_2025",
    "cams_eac4_pm10_full_year_2025",
]:
    folder = r / name
    files = list(folder.glob("governorate_*3period*.csv"))
    print("\\nFOLDER", name)
    for f in files:
        try:
            df = pd.read_csv(f)
            cols = [
                c
                for c in df.columns
                if c
                in (
                    "period_start_date",
                    "period",
                    "governorate_code",
                    "pm25_mean_ug_m3",
                    "pm10_mean_ug_m3",
                    "sample_count",
                    "expected_samples",
                    "is_complete",
                    "missing_samples",
                )
            ]
            sub = df[
                (
                    df["period_start_date"]
                    .astype(str)
                    .str.contains("2024-12-31|2025-01-01")
                )
                & (df["period"].astype(str) == "evening_night")
            ]
            print("FILE", f.name, "rows", len(df), "subset", len(sub), "cols", cols)
            print(sub[cols].head(5).to_string(index=False))
        except Exception as e:
            print("ERROR", f, e)
pout = r / "cams_eac4_reanalysis_supervised_v1" / "paired_periods_all.parquet"
df = pd.read_parquet(pout)
s = df[
    (df.period_start_date.astype(str).isin(["2024-12-30", "2024-12-31", "2025-01-01"]))
    & (df.period == "evening_night")
]
print("\\nPAIRED TARGETS")
print(
    s[
        [
            "year",
            "governorate_code",
            "period_start_date",
            "period",
            "pm25_value_ug_m3",
            "pm10_value_ug_m3",
            "pm25_sample_count",
            "pm10_sample_count",
            "pm25_expected_samples",
            "pm10_expected_samples",
            "pm25_is_complete",
            "pm10_is_complete",
            "cross_pollutant_order_valid",
            "training_label_eligible",
        ]
    ]
    .head(90)
    .to_string(index=False)
)
