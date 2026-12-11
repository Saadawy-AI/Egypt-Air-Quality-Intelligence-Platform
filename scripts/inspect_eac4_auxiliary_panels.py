from pathlib import Path
import pandas as pd

R = Path(__file__).resolve().parents[1]
for rel in [
    "data/staging/research/cams_eac4_additional_governorate_aggregation_2024_2025/2024/single_governorate_3period.parquet",
    "data/staging/research/cams_eac4_additional_governorate_aggregation_2024_2025/2024/gases_governorate_3period.parquet",
    "data/staging/research/cams_eac4_additional_governorate_aggregation_2024_2025/2025/single_governorate_3period.parquet",
    "data/staging/research/cams_eac4_additional_governorate_aggregation_2024_2025/2025/gases_governorate_3period.parquet",
]:
    p = R / rel
    d = pd.read_parquet(p)
    print("\n", rel, d.shape, list(d.columns))
    print(d.head(3).to_string(index=False)[:2500])
