from __future__ import annotations
import csv
import gzip
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path
import numpy as np
from shapely.geometry import shape, Point
from shapely import contains_xy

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
DATA = ROOT / "data/processed/analytics_backfill/cams_global_pm25_2025-12_2026-11"
RAW = DATA / "raw_batches"
GEO = ROOT / "data/reference/geography/capmas_governorates_2017.geojson"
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
geo = json.loads(GEO.read_text(encoding="utf-8"))
polygons, candidates = {}, []
for feature in geo["features"]:
    code = str(feature["properties"]["Gov_Code"]).zfill(2)
    polygon = shape(feature["geometry"])
    polygons[code] = polygon
    minx, miny, maxx, maxy = polygon.bounds
    xs = np.round(
        np.arange(math.ceil((minx - 0.3) / 0.4), math.floor((maxx - 0.3) / 0.4) + 1)
        * 0.4
        + 0.3,
        4,
    )
    ys = np.round(
        np.arange(math.ceil((miny - 0.3) / 0.4), math.floor((maxy - 0.3) / 0.4) + 1)
        * 0.4
        + 0.3,
        4,
    )
    xx, yy = np.meshgrid(xs, ys)
    mask = contains_xy(polygon, xx, yy)
    for lat, lon in zip(yy[mask], xx[mask]):
        candidates.append((code, float(lat), float(lon)))
if len(polygons) != 27 or len(candidates) != 565:
    raise RuntimeError(
        f"CAPMAS grid mismatch: {len(polygons)} polygons, {len(candidates)} cells"
    )
rows = []
seen = set()
for batch_no, offset in enumerate(range(0, len(candidates), 50), 1):
    batch = candidates[offset : offset + 50]
    raw_path = RAW / f"batch_{batch_no:03d}.json.gz"
    with gzip.open(raw_path, "rt", encoding="utf-8") as f:
        saved = json.load(f)
    items = (
        saved["response"]
        if isinstance(saved["response"], list)
        else [saved["response"]]
    )
    if len(items) != len(batch):
        raise RuntimeError(f"batch {batch_no} response count mismatch")
    for pos, ((code, req_lat, req_lon), item) in enumerate(zip(batch, items)):
        lat, lon = round(float(item["latitude"]), 5), round(float(item["longitude"]), 5)
        if not polygons[code].contains(Point(lon, lat)):
            continue
        key = (code, lat, lon)
        if key in seen:
            continue
        seen.add(key)
        weight = math.sin(math.radians(lat + 0.2)) - math.sin(math.radians(lat - 0.2))
        rows.append(
            {
                "batch_no": batch_no,
                "point_index": pos,
                "governorate_code": code,
                "request_latitude": req_lat,
                "request_longitude": req_lon,
                "response_latitude": lat,
                "response_longitude": lon,
                "cell_area_weight": weight,
            }
        )
if len(rows) != 565:
    raise RuntimeError(f"Expected 565 unique cells; got {len(rows)}")
stage = Path(tempfile.gettempdir()) / "eaqi_cams_spark_stage_2025_12_2026_11"
if stage.exists():
    shutil.rmtree(stage)
stage.mkdir(parents=True)
for p in sorted(RAW.glob("batch_*.json.gz")):
    shutil.copy2(p, stage / p.name)
with (stage / "grid_cell_governorate_mapping.csv").open(
    "w", newline="", encoding="utf-8"
) as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
shutil.copy2(
    DATA / "fact_governorate_air_quality_monthly.csv", stage / "baseline_monthly.csv"
)
shutil.copy2(DATA / "manifest.json", stage / "source_manifest.json")
meta = {
    "dataset": "eaqi_cams_global_hourly_raw_stage_v1",
    "period_start": "2025-12-01",
    "period_end": "2026-11-30",
    "raw_batch_files": 12,
    "candidate_cells": 565,
    "unique_in_polygon_cells": len(rows),
    "governorates": 27,
    "geojson_sha256": hashlib.sha256(GEO.read_bytes()).hexdigest(),
    "spatial_mapping": "Static reference mapping precomputed from CAPMAS polygons using the exact 0.4-degree grid-centre method; all hourly/daily/spatial/monthly aggregations are executed in PySpark.",
    "source": "Open-Meteo CAMS Global hourly PM2.5, model output, UTC, μg/m³",
}
(stage / "stage_manifest.json").write_text(
    json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(
    json.dumps(
        {
            "stage": str(stage),
            "files": len(list(stage.iterdir())),
            "mapping_rows": len(rows),
            "geojson_sha256": meta["geojson_sha256"],
        },
        ensure_ascii=False,
    )
)
