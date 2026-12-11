from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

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
sys.path.insert(0, str(ROOT))
from ingestion.config.governorates import GOVERNORATES  # noqa: E402

OUT = ROOT / "data/staging/research/open_meteo_weather_source_qualification_20261210"
OUT.mkdir(parents=True, exist_ok=True)
EXCLUDED = {"Damietta"}
NAMES = [name for name in GOVERNORATES if name not in EXCLUDED]
LATS = [GOVERNORATES[name]["latitude"] for name in NAMES]
LONS = [GOVERNORATES[name]["longitude"] for name in NAMES]
VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "surface_pressure",
    "precipitation",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main() -> int:
    params = {
        "latitude": ",".join(f"{v:.6f}" for v in LATS),
        "longitude": ",".join(f"{v:.6f}" for v in LONS),
        "hourly": ",".join(VARIABLES),
        "timezone": "UTC",
        "forecast_days": 7,
        "timeformat": "iso8601",
    }
    started = utc_now()
    response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params=params,
        timeout=(15, 90),
    )
    received = utc_now()
    response.raise_for_status()
    raw = response.content
    (OUT / "open_meteo_weather_7day_response.json").write_bytes(raw)
    payload = response.json()
    locations = payload if isinstance(payload, list) else [payload]
    if len(locations) != len(NAMES):
        raise RuntimeError(
            f"Expected {len(NAMES)} locations, received {len(locations)}"
        )
    rows = []
    for name, item in zip(NAMES, locations, strict=True):
        hourly = item.get("hourly") or {}
        times = hourly.get("time") or []
        variables = {}
        for variable in VARIABLES:
            values = hourly.get(variable) or []
            finite = [
                float(v) for v in values if isinstance(v, (int, float)) and v == v
            ]
            variables[variable] = {
                "value_count": len(values),
                "finite_count": len(finite),
                "missing_count": len(values) - len(finite),
                "minimum": min(finite) if finite else None,
                "maximum": max(finite) if finite else None,
            }
        rows.append(
            {
                "governorate": name,
                "time_count": len(times),
                "time_start_utc": times[0] if times else None,
                "time_end_utc": times[-1] if times else None,
                "variables": variables,
            }
        )
    result = {
        "audit_name": "Open-Meteo weather forecast source qualification",
        "status": "SOURCE_RESPONSE_RETRIEVED",
        "request": params,
        "request_started_at_utc": started,
        "response_received_at_utc": received,
        "http_status": response.status_code,
        "http_date": response.headers.get("Date"),
        "response_content_type": response.headers.get("Content-Type"),
        "response_bytes": len(raw),
        "response_sha256": hashlib.sha256(raw).hexdigest(),
        "governorate_count": len(rows),
        "governorates": rows,
        "provider_model_vintage_status": "NO_RESPONSE_BOUND_RUN_ID_OR_AVAILABILITY_METADATA_PROVIDED_BY_THIS_CLIENT",
        "target_semantics": "forecast_weather_output",
        "limitations": [
            "Weather is a predictor candidate, never a PM2.5/PM10 target or ground truth.",
            "This is one current snapshot and does not prove historical point-in-time availability.",
            "Open-Meteo weather provider model identity and provider availability are not response-bound in this capture.",
            "Damietta is excluded only to align this exploratory source qualification with the user-approved 26-governorate CAMS scope.",
        ],
    }
    (OUT / "open_meteo_weather_qualification.json").write_text(
        json.dumps(result, indent=2, allow_nan=False), encoding="utf-8"
    )
    print("OPEN_METEO_WEATHER_QUALIFICATION_COMPLETE")
    print(f"LOCATIONS={len(rows)} HTTP_STATUS={response.status_code}")
    print(f"RETRIEVED_AT_UTC={received}")
    print(f"RAW_SHA256={result['response_sha256']}")
    for variable in VARIABLES:
        counts = [row["variables"][variable]["finite_count"] for row in rows]
        lengths = [row["variables"][variable]["value_count"] for row in rows]
        full = sum(count == 168 for count in counts)
        print(
            f"{variable}: finite_min={min(counts)} finite_max={max(counts)} response_lengths={min(lengths)}..{max(lengths)} locations_168/168={full}/{len(rows)}"
        )
    print(f"OUTPUT={OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
