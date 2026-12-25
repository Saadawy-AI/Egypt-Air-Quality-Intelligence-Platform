import calendar
import gzip
import hashlib
import json
import math
import os
import time
from datetime import datetime, timezone, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import requests
from shapely.geometry import shape, Point
from shapely import contains_xy

ROOT = Path(__file__).resolve().parents[1]
GEO_OVERRIDE = os.getenv("EAQI_CAPMAS_GEOJSON_PATH", "").strip()
GEO_CANDIDATES = (
    (Path(GEO_OVERRIDE).expanduser(),)
    if GEO_OVERRIDE
    else (
        ROOT / "data/reference/geography/capmas_governorates_2017.geojson",
        ROOT / "06_Lakehouse_Storage/Analytics_Data/capmas_governorates_2017_validated.geojson",
    )
)
GEO = next((path.resolve() for path in GEO_CANDIDATES if path.is_file()), None)
if GEO is None:
    raise FileNotFoundError(
        "CAPMAS governorate GeoJSON was not found. Set EAQI_CAPMAS_GEOJSON_PATH, "
        "or materialize the tracked Analytics_Data GeoJSON with git lfs pull."
    )
OUT = ROOT / "data/processed/analytics_backfill/cams_global_pm25_2025-12_2026-11"
RAW = OUT / "raw_batches"
START, END = "2025-12-01", "2026-11-30"
REPORTING_TIMEZONE = "Africa/Cairo"
CODE_NAME = {
    "01": ("Cairo", "القاهرة"),
    "02": ("Alexandria", "الإسكندرية"),
    "03": ("Port Said", "بورسعيد"),
    "04": ("Suez", "السويس"),
    "11": ("Damietta", "دمياط"),
    "12": ("Dakahlia", "الدقهلية"),
    "13": ("Sharqia", "الشرقية"),
    "14": ("Qalyubia", "القليوبية"),
    "15": ("Kafr El Sheikh", "كفر الشيخ"),
    "16": ("Gharbia", "الغربية"),
    "17": ("Monufia", "المنوفية"),
    "18": ("Beheira", "البحيرة"),
    "19": ("Ismailia", "الإسماعيلية"),
    "21": ("Giza", "الجيزة"),
    "22": ("Beni Suef", "بني سويف"),
    "23": ("Fayoum", "الفيوم"),
    "24": ("Minya", "المنيا"),
    "25": ("Assiut", "أسيوط"),
    "26": ("Sohag", "سوهاج"),
    "27": ("Qena", "قنا"),
    "28": ("Aswan", "أسوان"),
    "29": ("Luxor", "الأقصر"),
    "31": ("Red Sea", "البحر الأحمر"),
    "32": ("New Valley", "الوادي الجديد"),
    "33": ("Matrouh", "مطروح"),
    "34": ("North Sinai", "شمال سيناء"),
    "35": ("South Sinai", "جنوب سيناء"),
}
OUT.mkdir(parents=True, exist_ok=True)
RAW.mkdir(parents=True, exist_ok=True)

geo = json.loads(GEO.read_text(encoding="utf-8"))
polygons, candidates = {}, []
for feature in geo["features"]:
    code = str(feature["properties"]["Gov_Code"]).zfill(2)
    en, ar = CODE_NAME[code]
    polygon = shape(feature["geometry"])
    polygons[code] = polygon
    minx, miny, maxx, maxy = polygon.bounds
    offset, step = 0.3, 0.4
    xs = np.round(
        np.arange(
            math.ceil((minx - offset) / step), math.floor((maxx - offset) / step) + 1
        )
        * step
        + offset,
        4,
    )
    ys = np.round(
        np.arange(
            math.ceil((miny - offset) / step), math.floor((maxy - offset) / step) + 1
        )
        * step
        + offset,
        4,
    )
    xx, yy = np.meshgrid(xs, ys)
    for lat, lon in zip(
        yy[contains_xy(polygon, xx, yy)], xx[contains_xy(polygon, xx, yy)]
    ):
        candidates.append(
            {"code": code, "lat": float(lat), "lon": float(lon), "en": en, "ar": ar}
        )
if len(polygons) != 27 or len(candidates) != 565:
    raise RuntimeError(
        f"Unexpected CAPMAS grid: polygons={len(polygons)}, candidate cells={len(candidates)}"
    )

meta_response = requests.get(
    "https://openmeteo.s3.amazonaws.com/data/cams_global/static/meta.json", timeout=45
)
meta_response.raise_for_status()
model_meta = meta_response.json()
# Open-Meteo serves this endpoint on an hourly axis. CAMS Global itself
# is a 3-hourly native product; the API interpolates model output to 1 hour.
api_served_seconds = int(model_meta["temporal_resolution_seconds"])
if api_served_seconds != 3600:
    raise RuntimeError(
        "Open-Meteo API-served temporal resolution changed: "
        f"temporal_resolution_seconds={api_served_seconds}; stop for review"
    )

# Reuse the eight already validated batches; fetch only the four missing batches.
cell_daily = {}
seen_cells = set()
batch_count = math.ceil(len(candidates) / 50)
for batch_no, offset in enumerate(range(0, len(candidates), 50), 1):
    batch = candidates[offset : offset + 50]
    raw_path = RAW / f"batch_{batch_no:03d}.json.gz"
    if raw_path.exists():
        with gzip.open(raw_path, "rt", encoding="utf-8") as handle:
            saved = json.load(handle)
        payload = saved["response"]
        print(f"REUSE batch={batch_no} cached", flush=True)
    else:
        params = {
            "latitude": ",".join(str(p["lat"]) for p in batch),
            "longitude": ",".join(str(p["lon"]) for p in batch),
            "hourly": "pm2_5",
            "start_date": START,
            "end_date": END,
            "timezone": "UTC",
            "domains": "cams_global",
            "cell_selection": "nearest",
        }
        payload = None
        for attempt in range(1, 4):
            if batch_no > 9 or attempt > 1:
                time.sleep(20 if attempt == 1 else 90)
            response = requests.get(
                "https://air-quality-api.open-meteo.com/v1/air-quality",
                params=params,
                timeout=240,
            )
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                wait = (
                    max(120, int(retry_after))
                    if retry_after and retry_after.isdigit()
                    else 120
                )
                print(f"RATE_LIMIT batch={batch_no} wait={wait}s", flush=True)
                time.sleep(wait)
                continue
            response.raise_for_status()
            payload = response.json()
            break
        if payload is None:
            raise RuntimeError(
                f"Could not retrieve batch {batch_no}; existing batches preserved"
            )
        tmp_path = raw_path.with_suffix(".json.gz.tmp")
        with gzip.open(tmp_path, "wt", encoding="utf-8") as handle:
            json.dump(
                {
                    "request": params,
                    "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                    "response": payload,
                },
                handle,
                separators=(",", ":"),
            )
        tmp_path.replace(raw_path)
        print(f"FETCHED batch={batch_no}/{batch_count}", flush=True)

    items = payload if isinstance(payload, list) else [payload]
    if len(items) != len(batch):
        raise RuntimeError(
            f"Batch {batch_no}: expected {len(batch)} responses, got {len(items)}"
        )
    for point, item in zip(batch, items):
        hourly = item.get("hourly") or {}
        times, values = hourly.get("time") or [], hourly.get("pm2_5") or []
        if len(times) != 8760 or len(values) != 8760:
            raise RuntimeError(f"Bad hourly array length for batch {batch_no}")
        if times[0] != "2025-12-01T00:00" or times[-1] != "2026-11-30T23:00":
            raise RuntimeError("Unexpected timestamp boundaries")
        if item.get("hourly_units", {}).get("pm2_5") not in ("μg/m³", "µg/m³"):
            raise RuntimeError("Unexpected PM2.5 unit")
        lat, lon = round(float(item["latitude"]), 5), round(float(item["longitude"]), 5)
        code = point["code"]
        if not polygons[code].contains(Point(lon, lat)):
            continue
        key = (code, lat, lon)
        if key in seen_cells:
            continue
        seen_cells.add(key)
        arr = np.array(
            [np.nan if x is None else float(x) for x in values], dtype=np.float64
        )
        if np.any(np.isfinite(arr) & (arr < 0)):
            raise RuntimeError(f"Negative PM2.5 at {key}")
        # Group absolute UTC instants by Cairo-local calendar day. Cairo days
        # may contain 23, 24 or 25 hourly instants around daylight-saving changes.
        cairo_zone = ZoneInfo(REPORTING_TIMEZONE)
        day_buckets = {}
        for timestamp, value in zip(times, arr):
            instant = datetime.fromisoformat(str(timestamp))
            if instant.tzinfo is None:
                instant = instant.replace(tzinfo=timezone.utc)
            local_day = instant.astimezone(cairo_zone).date()
            day_buckets.setdefault(local_day, []).append(value)

        daily = {}
        for local_day, values_for_day in day_buckets.items():
            local_start = datetime.combine(
                local_day, datetime.min.time(), tzinfo=cairo_zone
            )
            local_end = datetime.combine(
                local_day + timedelta(days=1), datetime.min.time(), tzinfo=cairo_zone
            )
            expected_hours = int(
                (
                    local_end.astimezone(timezone.utc)
                    - local_start.astimezone(timezone.utc)
                ).total_seconds()
                // 3600
            )
            day_values = np.asarray(values_for_day, dtype=np.float64)
            valid = day_values[np.isfinite(day_values)]
            if valid.size >= math.ceil(expected_hours * 0.95):
                daily[local_day.toordinal()] = float(valid.mean())
        cell_area_weight = math.sin(math.radians(lat + 0.2)) - math.sin(
            math.radians(lat - 0.2)
        )
        cell_daily[key] = (daily, cell_area_weight)

expected_cells = {code: 0 for code in polygons}
for p in candidates:
    expected_cells[p["code"]] += 1
if len(seen_cells) != 565:
    raise RuntimeError(
        f"Expected 565 unique in-polygon cells; received {len(seen_cells)}"
    )
if len({code for code, _, _ in seen_cells}) != 27:
    raise RuntimeError("Not all 27 governorates have grid cells")

# Spatially aggregate daily cell means with exact latitude-band area weights.
daily_gov = {}
for (code, lat, lon), (daily, weight) in cell_daily.items():
    for ordinal, value in daily.items():
        entry = daily_gov.setdefault(
            (code, ordinal), {"weighted_sum": 0.0, "weight_sum": 0.0, "cells": 0}
        )
        entry["weighted_sum"] += value * weight
        entry["weight_sum"] += weight
        entry["cells"] += 1

rows = []
for code in sorted(polygons):
    en, ar = CODE_NAME[code]
    for month in range(1, 13):
        year = 2025 if month == 12 else 2026
        if month == 12:
            year = 2025
        elif month >= 1:
            year = 2026
        days_in_month = calendar.monthrange(year, month)[1]
        month_start = date(year, month, 1)
        day_values, spatial_coverages, contributing_cells = [], [], set()
        for day_no in range(days_in_month):
            ordinal = month_start.toordinal() + day_no
            entry = daily_gov.get((code, ordinal))
            if entry:
                spatial = 100.0 * entry["cells"] / expected_cells[code]
                spatial_coverages.append(spatial)
                if spatial >= 95.0:
                    day_values.append(entry["weighted_sum"] / entry["weight_sum"])
        if not day_values:
            continue
        valid_days = len(day_values)
        temporal = 100.0 * valid_days / days_in_month
        spatial_min = min(spatial_coverages) if spatial_coverages else 0.0
        # Count distinct cells contributing on at least one valid day.
        for (cell_code, lat, lon), (daily, weight) in cell_daily.items():
            if cell_code == code and any(
                month_start.toordinal() <= d < month_start.toordinal() + days_in_month
                for d in daily
            ):
                contributing_cells.add((lat, lon))
        rows.append(
            {
                "month_start_date": month_start.isoformat(),
                "governorate_key": int(code),
                "governorate_code": code,
                "name_en": en,
                "name_ar": ar,
                "metric_code": "PM25",
                "metric_name": "PM2.5",
                "canonical_unit": "μg/m³",
                "source_code": "open_meteo_cams_global",
                "source_name": "Open-Meteo CAMS Global",
                "sum_daily_average_value": round(sum(day_values), 8),
                "average_value": round(float(np.mean(day_values)), 8),
                "min_value": round(min(day_values), 8),
                "max_value": round(max(day_values), 8),
                "valid_day_count": valid_days,
                "expected_day_count": days_in_month,
                "temporal_coverage_pct": round(temporal, 4),
                "grid_cell_count": len(contributing_cells),
                "expected_grid_cell_count": expected_cells[code],
                "spatial_coverage_pct": round(spatial_min, 4),
            }
        )

if len(rows) != 324:
    raise RuntimeError(f"Expected 324 governorate-month rows; got {len(rows)}")
csv_path = OUT / "fact_governorate_air_quality_monthly.csv"
with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
    writer = __import__("csv").DictWriter(handle, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

generated_utc = datetime.now(timezone.utc)
manifest = {
    "dataset": "eaqi_analytics_cams_global_pm25_monthly_v1",
    "created_at_utc": generated_utc.isoformat(),
    "created_at_cairo": generated_utc.astimezone(
        ZoneInfo(REPORTING_TIMEZONE)
    ).isoformat(),
    "reporting_timezone": REPORTING_TIMEZONE,
    "canonical_storage_timezone": "UTC",
    "daily_hourly_completeness_threshold_pct": 95,
    "period_start": START,
    "period_end": END,
    "grain": "month x governorate x PM2.5 x source",
    "governorates": 27,
    "candidate_grid_cells": 565,
    "retrieved_unique_in_polygon_cells": len(seen_cells),
    "monthly_fact_rows": len(rows),
    "source": {
        "source_code": "open_meteo_cams_global",
        "source_type": "model_output",
        "model": "CAMS Global",
        "documented_native_temporal_resolution_seconds": 10800,
        "api_served_temporal_resolution_seconds": api_served_seconds,
        "spatial_resolution": "0.4 degrees (~45 km)",
        "unit": "μg/m³",
        "note": "UTC hourly source instants are grouped by Africa/Cairo calendar day; per-cell daily means require 95% of expected local-day hours; Gold contains monthly grain only.",
    },
    "geography": {
        "file": str(GEO.relative_to(ROOT)) if GEO.is_relative_to(ROOT) else str(GEO),
        "sha256": hashlib.sha256(GEO.read_bytes()).hexdigest(),
        "sampling": "CAMS 0.4-degree grid centres within CAPMAS governorate polygons",
        "area_weight": "sin(latitude+0.2deg)-sin(latitude-0.2deg), radians",
    },
    "quality": {
        "minimum_temporal_coverage_pct": min(r["temporal_coverage_pct"] for r in rows),
        "minimum_spatial_coverage_pct": min(r["spatial_coverage_pct"] for r in rows),
        "rows_meeting_95pct_temporal": sum(
            r["temporal_coverage_pct"] >= 95 for r in rows
        ),
        "rows_meeting_95pct_spatial": sum(
            r["spatial_coverage_pct"] >= 95 for r in rows
        ),
        "eligible_rows": sum(
            r["temporal_coverage_pct"] >= 95 and r["spatial_coverage_pct"] >= 95
            for r in rows
        ),
    },
}
(OUT / "manifest.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
)
print("BACKFILL_AND_MONTHLY_AGGREGATION_COMPLETE")
print(json.dumps(manifest, ensure_ascii=False, indent=2), flush=True)
