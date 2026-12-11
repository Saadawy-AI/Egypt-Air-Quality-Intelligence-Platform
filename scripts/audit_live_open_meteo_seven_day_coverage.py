"""Read-only live seven-day coverage audit for all EAQI governorates."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from ingestion.config.governorates import GOVERNORATES

TZ = ZoneInfo("Africa/Cairo")
DAYS = 7
SOURCES = {
    "air_quality": (
        "https://air-quality-api.open-meteo.com/v1/air-quality",
        "us_aqi,pm2_5",
        {"domains": "cams_global"},
        ("us_aqi", "pm2_5"),
    ),
    "weather": (
        "https://api.open-meteo.com/v1/forecast",
        "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation",
        {},
        ("temperature_2m", "relative_humidity_2m", "wind_speed_10m", "precipitation"),
    ),
}


def fetch(name, spec):
    endpoint, hourly_vars, extra, variables = spec
    names = list(GOVERNORATES)
    params = {
        "latitude": ",".join(str(GOVERNORATES[n]["latitude"]) for n in names),
        "longitude": ",".join(str(GOVERNORATES[n]["longitude"]) for n in names),
        "hourly": hourly_vars,
        "timezone": "UTC",
        "forecast_days": DAYS,
        **extra,
    }
    req = Request(
        endpoint + "?" + urlencode(params),
        headers={"User-Agent": "EAQI-ML-Readiness-Audit/1.0"},
    )
    with urlopen(req, timeout=90) as response:
        payload = json.load(response)
    items = payload if isinstance(payload, list) else [payload]
    if len(items) != len(names):
        raise RuntimeError(
            f"{name}: expected {len(names)} location responses, got {len(items)}"
        )
    results = []
    for governorate, item in zip(names, items):
        hourly = item.get("hourly") or {}
        times = hourly.get("time") or []
        if not times:
            results.append({"governorate": governorate, "error": "no_hourly_times"})
            continue
        by_date = defaultdict(
            lambda: {
                "timestamps": 0,
                "valid": defaultdict(int),
                "nulls": defaultdict(int),
            }
        )
        intervals = []
        parsed = []
        for raw in times:
            ts = datetime.fromisoformat(raw)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            parsed.append(ts)
        for left, right in zip(parsed, parsed[1:]):
            intervals.append(int((right - left).total_seconds() // 60))
        for idx, ts in enumerate(parsed):
            local = ts.astimezone(TZ)
            bucket = by_date[local.date().isoformat()]
            bucket["timestamps"] += 1
            for var in variables:
                values = hourly.get(var) or []
                value = values[idx] if idx < len(values) else None
                if value is None:
                    bucket["nulls"][var] += 1
                else:
                    bucket["valid"][var] += 1
        day_summary = []
        for day, info in sorted(by_date.items()):
            day_summary.append(
                {
                    "local_date": day,
                    "api_timestamp_count": info["timestamps"],
                    "valid": dict(info["valid"]),
                    "nulls": dict(info["nulls"]),
                }
            )
        results.append(
            {
                "governorate": governorate,
                "timezone_returned": item.get("timezone"),
                "utc_offset_seconds": item.get("utc_offset_seconds"),
                "api_timestamp_count": len(times),
                "first_valid_time_utc": parsed[0].isoformat(),
                "last_valid_time_utc": parsed[-1].isoformat(),
                "api_intervals_minutes": sorted(set(intervals)),
                "days": day_summary,
            }
        )
    return results


def main():
    report = {
        "audit": "live_open_meteo_seven_day_coverage",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_forecast_days": DAYS,
        "governorate_count": len(GOVERNORATES),
        "sources": {},
    }
    for name, spec in SOURCES.items():
        report["sources"][name] = fetch(name, spec)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
