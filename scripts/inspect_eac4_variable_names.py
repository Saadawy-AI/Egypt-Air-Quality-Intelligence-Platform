from pathlib import Path
import pandas as pd

r = Path(".")
for year in (2024, 2025):
    for f in (
        "single_governorate_3period.parquet",
        "gases_governorate_3period.parquet",
    ):
        d = pd.read_parquet(
            r
            / "data/staging/research/cams_eac4_additional_governorate_aggregation_2024_2025"
            / str(year)
            / f
        )
        print(
            year,
            f,
            sorted(d.variable.unique()),
            "rows",
            len(d),
            "complete",
            int(d.is_complete.sum()),
        )
