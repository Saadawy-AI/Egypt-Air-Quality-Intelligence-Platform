"""Read-only OpenAQ Egypt location/sensor availability inventory; writes research staging only."""

from pathlib import Path
import json
import hashlib
from datetime import datetime, timezone
from ingestion.openaq.client import OpenAQClient

ROOT = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
OUT = ROOT / "data/staging/research/openaq_availability_inventory_20261210"
OUT.mkdir(parents=True, exist_ok=True)
observed = datetime.now(timezone.utc).isoformat()
client = OpenAQClient()
locations = []
sensors = []
errors = []
try:
    locations = client.get_all_egypt_locations()
    for loc in locations:
        lid = loc.get("id")
        if lid is None:
            continue
        try:
            for sensor in client.get_sensors(lid):
                p = sensor.get("parameter") or {}
                sensors.append(
                    {
                        "location_id": lid,
                        "location_name": loc.get("name"),
                        "locality": loc.get("locality"),
                        "country": loc.get("country"),
                        "latitude": (loc.get("coordinates") or {}).get("latitude"),
                        "longitude": (loc.get("coordinates") or {}).get("longitude"),
                        "sensor_id": sensor.get("id"),
                        "parameter_name": p.get("name"),
                        "parameter_display_name": p.get("displayName"),
                        "units": p.get("units"),
                        "datetime_first": sensor.get("datetimeFirst"),
                        "datetime_last": sensor.get("datetimeLast"),
                        "latest": sensor.get("latest"),
                        "coverage": sensor.get("coverage"),
                        "sensor_name": sensor.get("name"),
                    }
                )
        except Exception as e:
            errors.append(
                {
                    "location_id": lid,
                    "error_type": type(e).__name__,
                    "error": str(e)[:500],
                }
            )
finally:
    client.close()


def dump(name, rows):
    p = OUT / name
    with p.open("w", encoding="utf-8", newline="\n") as f:
        for x in rows:
            f.write(json.dumps(x, ensure_ascii=False, default=str) + "\n")
    return {
        "file": name,
        "rows": len(rows),
        "bytes": p.stat().st_size,
        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
    }


loc_meta = dump("locations.jsonl", locations)
sen_meta = dump("sensors.jsonl", sensors)
err_meta = dump("errors.jsonl", errors)
summary = {
    "source": "OpenAQ API v3",
    "observed_at_utc": observed,
    "locations": len(locations),
    "sensors": len(sensors),
    "errors": len(errors),
    "sensors_by_parameter": {},
    "sensor_date_min": min(
        (str(x.get("datetime_first")) for x in sensors if x.get("datetime_first")),
        default=None,
    ),
    "sensor_date_max": max(
        (str(x.get("datetime_last")) for x in sensors if x.get("datetime_last")),
        default=None,
    ),
    "files": [loc_meta, sen_meta, err_meta],
    "measurements_downloaded": False,
    "bronze_or_silver_modified": False,
}
for x in sensors:
    key = str(x.get("parameter_name") or "unknown").lower()
    summary["sensors_by_parameter"][key] = (
        summary["sensors_by_parameter"].get(key, 0) + 1
    )
(OUT / "manifest.json").write_text(
    json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
)
print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
