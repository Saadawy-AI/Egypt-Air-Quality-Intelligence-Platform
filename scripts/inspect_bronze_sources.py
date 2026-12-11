from pathlib import Path
import pandas as pd

r = Path("data/bronze")
for sub in ("air_quality", "weather", "openaq_measurements"):
    files = list((r / sub).rglob("*.parquet"))
    print(
        "\n",
        sub,
        "parquet_files",
        len(files),
        "sample",
        [(p.name, p.stat().st_size) for p in files[:3]],
    )
    if files:
        try:
            d = pd.read_parquet(files[0])
            print("shape", d.shape, "columns", list(d.columns))
            print(d.head(2).to_string(index=False)[:2000])
        except Exception as e:
            print("READ_ERROR", repr(e))
