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

OUT = (
    ROOT / "data/staging/research/open_meteo_air_quality_source_qualification_20261210"
)
OUT.mkdir(parents=True, exist_ok=True)
EXCLUDED = {
    "Damietta"
}  # Align source scope with accepted 26-governorate CAMS coverage.
NAMES = [name for name in GOVERNORATES if name not in EXCLUDED]
LATS = [GOVERNORATES[name]["latitude"] for name in NAMES]
LONS = [GOVERNORATES[name]["longitude"] for name in NAMES]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def request_json(url: str, params: dict) -> tuple[requests.Response, dict, str, str]:
    started = utc_now()
    response = requests.get(url, params=params, timeout=(15, 90))
    received = utc_now()
    response.raise_for_status()
    payload = response.json()
    return response, payload, started, received


def normalize_locations(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("hourly"), dict):
        return [payload]
    raise ValueError(
        f"Unexpected multi-location response type: {type(payload).__name__}"
    )


def main() -> int:
    aq_url = "https://air-quality-api.open-meteo.com/v1/air-quality"
    aq_params = {
        "latitude": ",".join(f"{v:.6f}" for v in LATS),
        "longitude": ",".join(f"{v:.6f}" for v in LONS),
        "hourly": "pm2_5,pm10",
        "timezone": "UTC",
        "forecast_days": 7,
        "domains": "cams_global",
        "timeformat": "iso8601",
    }
    response, payload, started, received = request_json(aq_url, aq_params)
    raw = response.content
    (OUT / "open_meteo_air_quality_7day_response.json").write_bytes(raw)
    raw_sha = hashlib.sha256(raw).hexdigest()
    locations = normalize_locations(payload)

    results = []
    if len(locations) != len(NAMES):
        raise RuntimeError(
            f"Expected {len(NAMES)} location responses, got {len(locations)}"
        )

    for name, item in zip(NAMES, locations, strict=True):
        hourly = item.get("hourly") or {}
        times = hourly.get("time") or []
        record = {
            "governorate": name,
            "latitude_returned": item.get("latitude"),
            "longitude_returned": item.get("longitude"),
            "timezone": item.get("timezone"),
            "utc_offset_seconds": item.get("utc_offset_seconds"),
            "time_count": len(times),
            "time_start_utc": times[0] if times else None,
            "time_end_utc": times[-1] if times else None,
            "variables": {},
        }
        for variable in ("pm2_5", "pm10"):
            values = hourly.get(variable) or []
            finite = [
                float(v) for v in values if isinstance(v, (int, float)) and v == v
            ]
            record["variables"][variable] = {
                "value_count": len(values),
                "finite_count": len(finite),
                "missing_count": len(values) - len(finite),
                "negative_count": sum(v < 0 for v in finite),
                "minimum_ug_m3": min(finite) if finite else None,
                "maximum_ug_m3": max(finite) if finite else None,
            }
        results.append(record)

    # The separate CAMS metadata endpoint is captured only as an unbound observation.
    metadata_url = (
        "https://openmeteo.s3.amazonaws.com/data/cams_global/static/meta.json"
    )
    metadata_status = "not_requested"
    metadata_observed = None
    metadata_sha = None
    metadata_error = None
    try:
        meta_response, meta_payload, meta_started, meta_received = request_json(
            metadata_url, {}
        )
        meta_raw = meta_response.content
        metadata_sha = hashlib.sha256(meta_raw).hexdigest()
        metadata_observed = {
            "request_started_at_utc": meta_started,
            "response_received_at_utc": meta_received,
            "http_date": meta_response.headers.get("Date"),
            "metadata": meta_payload,
            "response_sha256": metadata_sha,
            "binding_status": "SEPARATE_METADATA_ENDPOINT_NOT_BOUND_TO_AIR_QUALITY_RESPONSE",
        }
        metadata_status = "retrieved_unbound"
    except Exception as exc:  # The API forecast test is independently useful.
        metadata_status = "unavailable"
        metadata_error = f"{type(exc).__name__}: {str(exc)[:300]}"

    body = {
        "audit_name": "Open-Meteo CAMS Global five/seven-day air-quality source qualification",
        "status": "SOURCE_RESPONSE_RETRIEVED",
        "request": aq_params,
        "request_started_at_utc": started,
        "response_received_at_utc": received,
        "http_status": response.status_code,
        "http_date": response.headers.get("Date"),
        "response_content_type": response.headers.get("Content-Type"),
        "raw_response_bytes": len(raw),
        "raw_response_sha256": raw_sha,
        "governorate_count": len(results),
        "governorates": results,
        "provider_model_metadata_status": metadata_status,
        "provider_model_metadata_observed": metadata_observed,
        "provider_model_metadata_error": metadata_error,
        "limitations": [
            "This is an Open-Meteo API response whose stated source domain was explicitly set to cams_global.",
            "The response is a model forecast, not a ground-monitor observation.",
            "The separate latest-run metadata endpoint is not cryptographically or response-bound to this API response.",
            "Forecast coverage beyond the native CAMS Global five-day horizon must be established from actual non-null values, not the API parameter maximum.",
            "This single live snapshot qualifies source accessibility/coverage only; it does not qualify historical point-in-time training vintages or independent station skill.",
        ],
    }
    (OUT / "open_meteo_air_quality_qualification.json").write_text(
        json.dumps(body, indent=2, allow_nan=False), encoding="utf-8"
    )

    print("OPEN_METEO_QUALIFICATION_COMPLETE")
    print(f"LOCATIONS={len(results)}")
    print(f"HTTP_STATUS={response.status_code}")
    print(f"RETRIEVED_AT_UTC={received}")
    print(f"RAW_SHA256={raw_sha}")
    print(f"METADATA_STATUS={metadata_status}")
    print(f"METADATA_SHA256={metadata_sha}")
    for variable in ("pm2_5", "pm10"):
        counts = [x["variables"][variable]["finite_count"] for x in results]
        lengths = [x["variables"][variable]["value_count"] for x in results]
        print(
            f"{variable}: finite/hourly per-governorate min={min(counts)} max={max(counts)}; response_length min={min(lengths)} max={max(lengths)}"
        )
        full = sum(
            1 for x in results if x["variables"][variable]["finite_count"] == 168
        )
        print(f"{variable}: locations with 168/168 valid values={full}/{len(results)}")
    print(f"OUTPUT={OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
