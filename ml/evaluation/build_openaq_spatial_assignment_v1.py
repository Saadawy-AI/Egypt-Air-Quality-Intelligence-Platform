from pathlib import Path
import json
import hashlib
import pandas as pd
import pyarrow.parquet as pq
from shapely.geometry import shape, Point

ROOT = Path(r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform")
OBS = ROOT / "data/staging/research/openaq_observations_v1/observations_all.parquet"
GEO = (
    ROOT
    / "data/reference/geography/processed/capmas_governorates_2017_validated.geojson"
)
OUT = ROOT / "data/staging/research/openaq_spatial_assignment_v1"
OUT.mkdir(parents=True, exist_ok=True)
obs = pq.ParquetFile(OBS).read().to_pandas()
geo = json.loads(GEO.read_text(encoding="utf-8"))
polygons = []
for f in geo["features"]:
    p = f["properties"]
    polygons.append(
        {
            "code": str(p["governorate_code"]).zfill(2),
            "name": p["governorate_name_en"],
            "arabic": p.get("governorate_name_ar"),
            "geometry": shape(f["geometry"]),
        }
    )


def matches(lat, lon):
    pt = Point(float(lon), float(lat))
    return [p for p in polygons if p["geometry"].covers(pt)]


loc = obs[
    ["location_id", "location_name", "latitude", "longitude", "governorate"]
].drop_duplicates()
loc = loc.dropna(subset=["location_id", "latitude", "longitude"])
rows = []
for lid, g in loc.groupby("location_id"):
    coords = g[["latitude", "longitude"]].drop_duplicates()
    if len(coords) != 1:
        rows.append(
            {
                "location_id": int(lid),
                "status": "coordinate_conflict",
                "coordinate_pairs": len(coords),
            }
        )
        continue
    lat, lon = map(float, coords.iloc[0].tolist())
    direct, swapped = matches(lat, lon), matches(lon, lat)
    labels = sorted(
        set(str(x).strip() for x in g.governorate.dropna() if str(x).strip())
    )
    label = labels[0] if len(labels) == 1 else None
    direct_name = direct[0]["name"] if len(direct) == 1 else None
    swapped_name = swapped[0]["name"] if len(swapped) == 1 else None

    def norm(value):
        return (
            str(value).casefold().replace("governorate", "").strip() if value else None
        )

    if len(direct) == 1 and label and norm(direct_name) == norm(label):
        status = "unique_polygon_match_consistent_with_existing_label"
        accepted_candidate = direct_name
    elif (
        len(direct) == 1
        and len(swapped) == 1
        and label
        and norm(swapped_name) == norm(label)
        and norm(direct_name) != norm(label)
    ):
        status = "coordinate_axis_swap_suspected_existing_label_matches_swapped_point"
        accepted_candidate = None
    elif len(direct) == 1 and label and norm(direct_name) != norm(label):
        status = "spatial_existing_label_conflict_manual_review"
        accepted_candidate = None
    elif len(direct) == 1:
        status = "unique_polygon_match_label_missing"
        accepted_candidate = direct_name
    elif len(direct) == 0:
        status = "outside_all_polygons"
        accepted_candidate = None
    else:
        status = "ambiguous_polygon_match"
        accepted_candidate = None
    rows.append(
        {
            "location_id": int(lid),
            "location_name": g.location_name.dropna().iloc[0]
            if g.location_name.notna().any()
            else None,
            "latitude": lat,
            "longitude": lon,
            "existing_governorate_labels": "|".join(labels) if labels else None,
            "direct_polygon_matches": len(direct),
            "direct_polygon_governorate": direct_name,
            "swapped_coordinate_polygon_matches": len(swapped),
            "swapped_coordinate_governorate": swapped_name,
            "candidate_governorate": accepted_candidate,
            "status": status,
            "boundary_dataset": GEO.relative_to(ROOT).as_posix(),
            "boundary_dataset_sha256": hashlib.sha256(GEO.read_bytes()).hexdigest(),
            "spatial_method": "EPSG:4326 point-in-polygon; direct and axis-swapped diagnostic",
            "candidate_only_no_source_mutation": True,
        }
    )
result = pd.DataFrame(rows).sort_values("location_id")
result.to_csv(OUT / "location_governorate_spatial_candidates.csv", index=False)
sha = hashlib.sha256(GEO.read_bytes()).hexdigest()
summary = {
    "source_observation_rows": int(len(obs)),
    "unique_locations": int(obs.location_id.nunique()),
    "status_counts": result.status.value_counts().to_dict(),
    "locations_with_coordinate_axis_swap_suspected": int(
        result.status.str.startswith("coordinate_axis_swap").sum()
    ),
    "locations_with_manual_review_conflict": int(
        result.status.str.contains("conflict").sum()
    ),
    "source_dataset_modified": False,
    "governorate_assignments_published": False,
    "training_approval": False,
    "boundary_file": GEO.relative_to(ROOT).as_posix(),
    "boundary_sha256": sha,
    "crs": geo.get("crs", {}).get("properties", {}).get("name"),
}
(OUT / "manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))
print(result.to_string(index=False))
