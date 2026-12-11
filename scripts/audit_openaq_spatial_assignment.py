import gzip
import json
from pathlib import Path

try:
    from shapely.geometry import shape, Point
    from shapely.prepared import prep

    HAS_SHAPELY = True
except Exception as e:
    HAS_SHAPELY = False
    print("SHAPELY_IMPORT_ERROR", repr(e))

base = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
geo = base / "data/reference/egypt_governorates_capmas.geojson.gz"
with gzip.open(geo, "rt", encoding="utf-8") as f:
    gj = json.load(f)
print("GEOJSON_FEATURE_COUNT", len(gj.get("features", [])))
for feat in gj.get("features", [])[:3]:
    print("GEOJSON_PROPERTY_KEYS", list(feat.get("properties", {}).keys()))
    print("GEOJSON_PROPERTIES_SAMPLE", feat.get("properties", {}))
    break
polys = []
if HAS_SHAPELY:
    for feat in gj["features"]:
        props = feat.get("properties", {})
        name = next(
            (
                str(v)
                for k, v in props.items()
                if "gov" in k.lower() or "name" in k.lower()
            ),
            None,
        )
        geom = prep(shape(feat["geometry"]))
        polys.append((name, geom, props))
    for fn in ["openaq_pm25_historical.jsonl", "openaq_pm25_recent_30d_20261123.jsonl"]:
        p = base / "data/staging" / fn
        mapped = {}
        count = 0
        with p.open(encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                count += 1
                if r.get("governorate"):
                    continue
                pt = Point(float(r["longitude"]), float(r["latitude"]))
                hits = [
                    (name, props)
                    for name, g, props in polys
                    if g.contains(pt) or g.intersects(pt)
                ]
                key = tuple((h[0] for h in hits))
                mapped[key] = mapped.get(key, 0) + 1
        print(
            "SPATIAL_ASSIGNMENT",
            fn,
            {"rows": count, "unassigned_point_matches": mapped},
        )
