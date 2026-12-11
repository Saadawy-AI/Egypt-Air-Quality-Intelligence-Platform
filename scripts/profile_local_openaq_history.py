import json
from collections import Counter
from pathlib import Path

base = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
files = [
    base / "data/staging/openaq_pm25_historical.jsonl",
    base / "data/staging/openaq_pm25_recent_30d_20261123.jsonl",
]
for p in files:
    rows = 0
    bad = 0
    gov = Counter()
    loc = Counter()
    sensor = Counter()
    months = Counter()
    vals = []
    tmin = tmax = None
    with p.open(encoding="utf-8") as f:
        for line in f:
            try:
                x = json.loads(line)
            except Exception:
                bad += 1
                continue
            rows += 1
            g = x.get("governorate") or "UNASSIGNED"
            gov[g] += 1
            m = x.get("metadata") or {}
            loc[(m.get("location_id"), m.get("location_name"))] += 1
            sensor[m.get("sensor_id")] += 1
            ts = x.get("timestamp")
            if ts:
                months[ts[:7]] += 1
                tmin = ts if tmin is None or ts < tmin else tmin
                tmax = ts if tmax is None or ts > tmax else tmax
            try:
                vals.append(float((x.get("data") or {}).get("value")))
            except (TypeError, ValueError):
                pass
    print(
        {
            "file": str(p),
            "exists": p.exists(),
            "bytes": p.stat().st_size if p.exists() else None,
            "rows": rows,
            "bad": bad,
            "governorates": gov.most_common(),
            "locations": loc.most_common(20),
            "sensor_count": len(sensor),
            "date_min": tmin,
            "date_max": tmax,
            "month_count": len(months),
            "month_distribution": months.most_common(30),
            "value_count": len(vals),
            "value_min": min(vals) if vals else None,
            "value_max": max(vals) if vals else None,
        }
    )
