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
AQ_PATH = (
    ROOT
    / "data/staging/research/open_meteo_air_quality_source_qualification_20261210/open_meteo_air_quality_7day_response.json"
)
OUT = (
    ROOT
    / "data/staging/research/open_meteo_air_quality_source_qualification_20261210/open_meteo_air_quality_period_coverage.json"
)
CAIRO = ZoneInfo("Africa/Cairo")
POLLUTANTS = ["pm2_5", "pm10"]
PERIODS = {"morning": (6, 12), "midday": (12, 18), "evening_night": (18, 30)}


def timestamps(day: date, start: int, end: int) -> list[str]:
    values = []
    for hour in range(start, end):
        target_day = day + timedelta(days=hour // 24)
        local = datetime.combine(target_day, time(hour=hour % 24), tzinfo=CAIRO)
        values.append(local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M"))
    return values


def valid(value) -> bool:
    return isinstance(value, (int, float)) and value == value


def main() -> None:
    locations = json.loads(AQ_PATH.read_text(encoding="utf-8"))
    output = []
    for day_num in range(11, 16):
        day = date(2026, 12, day_num)
        daily = {"date_cairo": day.isoformat(), "periods": {}}
        for period, (start, end) in PERIODS.items():
            expected = timestamps(day, start, end)
            coverage = {pollutant: 0 for pollutant in POLLUTANTS}
            incomplete = {pollutant: [] for pollutant in POLLUTANTS}
            for location in locations:
                hourly = location.get("hourly") or {}
                index = {stamp: i for i, stamp in enumerate(hourly.get("time", []))}
                for pollutant in POLLUTANTS:
                    values = hourly.get(pollutant) or []
                    is_complete = all(
                        stamp in index
                        and index[stamp] < len(values)
                        and valid(values[index[stamp]])
                        for stamp in expected
                    )
                    if is_complete:
                        coverage[pollutant] += 1
                    else:
                        incomplete[pollutant].append(
                            location.get("name", location.get("latitude"))
                        )
            daily["periods"][period] = {
                "governorates_complete": coverage,
                "expected_hours": len(expected),
                "all_26_complete": {
                    p: coverage[p] == len(locations) for p in POLLUTANTS
                },
            }
        daily["full_date_complete"] = {
            p: all(daily["periods"][period]["all_26_complete"][p] for period in PERIODS)
            for p in POLLUTANTS
        }
        output.append(daily)
    OUT.write_text(
        json.dumps(
            {
                "timezone": "Africa/Cairo",
                "governorate_count": len(locations),
                "period_definitions": PERIODS,
                "days": output,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps(output, indent=2))
    print(f"OUTPUT={OUT}")


if __name__ == "__main__":
    main()
