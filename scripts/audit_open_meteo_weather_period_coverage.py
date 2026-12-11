from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
SOURCE = (
    ROOT
    / "data/staging/research/open_meteo_weather_source_qualification_20261210/open_meteo_weather_7day_response.json"
)
OUT = (
    ROOT
    / "data/staging/research/open_meteo_weather_source_qualification_20261210/open_meteo_weather_period_coverage.json"
)
CAIRO = ZoneInfo("Africa/Cairo")
VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "surface_pressure",
    "precipitation",
]
PERIODS = {"morning": (6, 12), "midday": (12, 18), "evening_night": (18, 30)}


def valid(value):
    return isinstance(value, (int, float)) and value == value


def main():
    locations = json.loads(SOURCE.read_text(encoding="utf-8"))
    results = []
    for day_num in range(11, 16):
        day = date(2026, 12, day_num)
        daily = {"date_cairo": day.isoformat(), "periods": {}}
        for period, (start, end) in PERIODS.items():
            stamps = []
            for h in range(start, end):
                target = day + timedelta(days=h // 24)
                local = datetime.combine(target, time(hour=h % 24), tzinfo=CAIRO)
                stamps.append(local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M"))
            coverage = {v: 0 for v in VARIABLES}
            for loc in locations:
                hourly = loc.get("hourly") or {}
                index = {stamp: i for i, stamp in enumerate(hourly.get("time", []))}
                for variable in VARIABLES:
                    values = hourly.get(variable) or []
                    if all(
                        stamp in index
                        and index[stamp] < len(values)
                        and valid(values[index[stamp]])
                        for stamp in stamps
                    ):
                        coverage[variable] += 1
            daily["periods"][period] = coverage
        daily["full_date_complete"] = {
            v: all(daily["periods"][period][v] == len(locations) for period in PERIODS)
            for v in VARIABLES
        }
        results.append(daily)
    OUT.write_text(
        json.dumps(
            {
                "governorate_count": len(locations),
                "period_definitions": PERIODS,
                "days": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps(results, indent=2))
    print(f"OUTPUT={OUT}")


if __name__ == "__main__":
    main()
