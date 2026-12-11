import json
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime
from ingestion.utils.measurement_identity import identify

base = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
files = [
    base / "data/staging/openaq_pm25_historical.jsonl",
    base / "data/staging/openaq_pm25_recent_30d_20261123.jsonl",
]
sets = []
for p in files:
    d = {}
    for line in p.open(encoding="utf-8"):
        r = json.loads(line)
        ident, fp = identify(r)
        d[ident] = (fp, r)
    sets.append(d)
common = set(sets[0]) & set(sets[1])
same = sum(sets[0][k][0] == sets[1][k][0] for k in common)
conflict = sum(sets[0][k][0] != sets[1][k][0] for k in common)
print(
    "CROSS_FILE_IDENTITY",
    {
        "historical": len(sets[0]),
        "recent": len(sets[1]),
        "overlap": len(common),
        "exact_same": same,
        "conflicts": conflict,
        "new_recent_identities": len(set(sets[1]) - set(sets[0])),
    },
)

by_sensor = defaultdict(list)
for ident, (fp, r) in sets[0].items():
    m = r.get("metadata") or {}
    by_sensor[
        (m.get("location_id"), m.get("location_name"), m.get("sensor_id"))
    ].append(r)
for key, rs in sorted(by_sensor.items(), key=lambda x: str(x[0])):
    ts = sorted(
        datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")) for r in rs
    )
    months = sorted({t.strftime("%Y-%m") for t in ts})
    days = sorted({t.date() for t in ts})
    deltas = Counter(
        round((b - a).total_seconds() / 3600, 3) for a, b in zip(ts, ts[1:])
    )
    print(
        "SENSOR_PROFILE",
        {
            "sensor": key,
            "rows": len(rs),
            "start": str(ts[0]),
            "end": str(ts[-1]),
            "months": len(months),
            "month_list": months,
            "days_with_data": len(days),
            "median_gap_hours": sorted(
                (b - a).total_seconds() / 3600 for a, b in zip(ts, ts[1:])
            )[len(ts[1:]) // 2]
            if len(ts) > 1
            else None,
            "gap_distribution_top": deltas.most_common(8),
            "mean_pm25": sum(float(r["data"]["value"]) for r in rs) / len(rs),
        },
    )
