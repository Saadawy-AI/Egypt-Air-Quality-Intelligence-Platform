from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq

R = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
o = pq.read_table(
    R / "data/staging/research/openaq_observations_v1/observations_all.parquet"
).to_pandas()
o["timestamp_utc"] = pd.to_datetime(o.timestamp_utc, utc=True)
rows = []
for (sid, poll), g in o.groupby(["sensor_id", "pollutant"]):
    present = pd.DatetimeIndex(
        g.timestamp_utc.dt.floor("h").drop_duplicates().sort_values()
    )
    if not len(present):
        continue
    full = pd.date_range(present.min(), present.max(), freq="h", tz="UTC")
    missing = full.difference(present)
    if not len(missing):
        continue
    start = prev = missing[0]
    n = 1
    for x in missing[1:]:
        if x - prev == pd.Timedelta(hours=1):
            n += 1
        else:
            rows.append(
                {
                    "sensor_id": int(sid),
                    "pollutant": poll,
                    "gap_start_utc": start.isoformat(),
                    "gap_end_utc": prev.isoformat(),
                    "missing_hours": n,
                }
            )
            start = x
            n = 1
        prev = x
    rows.append(
        {
            "sensor_id": int(sid),
            "pollutant": poll,
            "gap_start_utc": start.isoformat(),
            "gap_end_utc": prev.isoformat(),
            "missing_hours": n,
        }
    )
out = R / "data/staging/research/openaq_temporal_cross_source_v1"
pd.DataFrame(rows).sort_values(["pollutant", "sensor_id", "gap_start_utc"]).to_csv(
    out / "missing_hour_gaps.csv", index=False
)
p = out / "openaq_cams_eac4_governorate_period_matched.parquet"
t = pq.read_table(p)
print("GAP_RUNS", len(rows), "GAP_HOURS", sum(x["missing_hours"] for x in rows))
print("CAMS_MATCH_SCHEMA", t.schema)
print("CAMS_MATCH_ROWS", t.num_rows)
w = out / "openaq_weather_v1_overlap_exploratory.csv"
print(
    "WEATHER_OVERLAP_EXISTS", w.exists(), "BYTES", w.stat().st_size if w.exists() else 0
)
