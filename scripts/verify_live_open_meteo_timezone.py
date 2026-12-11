"""Read-only live API contract check for Open-Meteo UTC response metadata."""

from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen


CAIRO = {"latitude": 30.0444, "longitude": 31.2357, "timezone": "UTC"}
ENDPOINTS = {
    "air_quality": (
        "https://air-quality-api.open-meteo.com/v1/air-quality",
        {"hourly": "pm2_5,us_aqi", "forecast_days": 1, "past_days": 1},
    ),
    "weather": (
        "https://api.open-meteo.com/v1/forecast",
        {
            "hourly": "temperature_2m,relative_humidity_2m",
            "forecast_days": 1,
            "past_days": 1,
        },
    ),
}


def main() -> int:
    failed = False
    for name, (endpoint, extra) in ENDPOINTS.items():
        query = urlencode({**CAIRO, **extra})
        request = Request(
            f"{endpoint}?{query}",
            headers={"User-Agent": "EAQI-ReadOnly-Contract-Check/1.0"},
        )
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.load(response)
            timezone = payload.get("timezone")
            offset = payload.get("utc_offset_seconds")
            hourly = payload.get("hourly", {})
            times = hourly.get("time", [])
            passed = (
                offset == 0
                and isinstance(timezone, str)
                and bool(timezone)
                and bool(times)
            )
            print(
                f"{name}|timezone={timezone}|utc_offset_seconds={offset}|"
                f"hourly_rows={len(times)}|{'PASS' if passed else 'FAIL'}"
            )
            failed = failed or not passed
        except Exception as exc:  # noqa: BLE001 - diagnostic tool reports API failure class only
            print(f"{name}|ERROR={type(exc).__name__}")
            failed = True
    print("OPEN_METEO_LIVE_UTC_METADATA=" + ("PASS" if not failed else "FAIL"))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
