from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import xarray as xr
from shapely import contains_xy
from shapely.geometry import shape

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

CAMSDIR = (
    ROOT / "data/staging/research/cams_global_forecast_source_qualification_20261201_v1"
)
GEOJSON = ROOT / "data/reference/geography/capmas_governorates_2017.geojson"
OUT_JSON = CAMSDIR / "capmas_code_spatial_support_audit.json"
OUT_MD = CAMSDIR / "CAPMAS_CODE_SPATIAL_SUPPORT_AUDIT.md"

ALIASES = {
    "Sharqia": "Sharkia",
    "North Sinia": "North Sinai",
    "South Sinia": "South Sinai",
}


def normalize_name(raw: str) -> str:
    cleaned = str(raw or "").strip()
    return ALIASES.get(cleaned, cleaned)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    geo = json.loads(GEOJSON.read_text(encoding="utf-8"))
    features = geo["features"]
    if len(features) != 27:
        raise RuntimeError(f"Expected 27 CAPMAS polygons, found {len(features)}")

    by_code = {}
    for feature in features:
        props = feature["properties"]
        code = str(props.get("Gov_Code") or props.get("كود_المحافظه") or "").strip()
        raw_name = str(props.get("Gov_name") or "").strip()
        canonical = normalize_name(raw_name)
        if not code or not canonical:
            raise RuntimeError(f"Missing CAPMAS code/name: {props}")
        if code in by_code:
            raise RuntimeError(f"Duplicate CAPMAS code {code}")
        if canonical not in GOVERNORATES:
            raise RuntimeError(
                f"CAPMAS name cannot be mapped: {raw_name!r} -> {canonical!r}"
            )
        by_code[code] = {
            "capmas_name_raw": raw_name,
            "canonical_governorate": canonical,
            "geometry": shape(feature["geometry"]),
        }

    mapped = [item["canonical_governorate"] for item in by_code.values()]
    if len(set(mapped)) != 27 or set(mapped) != set(GOVERNORATES):
        raise RuntimeError(
            "CAPMAS-code to application-governorate crosswalk is not 1:1"
        )

    run_files = sorted(CAMSDIR.glob("*.nc"))
    if len(run_files) != 2:
        raise RuntimeError(f"Expected two CAMS NetCDF files, found {len(run_files)}")

    grid_info = None
    cell_counts_by_code = None
    for path in run_files:
        with xr.open_dataset(path, decode_timedelta=True) as ds:
            lat = np.asarray(ds.latitude.values, dtype=float)
            lon = np.asarray(ds.longitude.values, dtype=float)
            x, y = np.meshgrid(lon, lat)
            counts = {
                code: int(contains_xy(item["geometry"], x, y).sum())
                for code, item in by_code.items()
            }
            if cell_counts_by_code is None:
                cell_counts_by_code = counts
                grid_info = {
                    "shape_lat_lon": [len(lat), len(lon)],
                    "resolution_degrees": 0.4,
                    "latitude_min_max": [float(lat.min()), float(lat.max())],
                    "longitude_min_max": [float(lon.min()), float(lon.max())],
                }
            elif counts != cell_counts_by_code:
                raise RuntimeError(
                    f"Governorate spatial support changed in {path.name}"
                )

    rows = []
    for code, item in sorted(
        by_code.items(), key=lambda pair: pair[1]["canonical_governorate"]
    ):
        count = cell_counts_by_code[code]
        rows.append(
            {
                "capmas_governorate_code": code,
                "capmas_name_raw": item["capmas_name_raw"],
                "canonical_governorate": item["canonical_governorate"],
                "inside_grid_cell_centres": count,
                "covered": count > 0,
                "included_in_product": item["canonical_governorate"] != "Damietta",
            }
        )

    missing = [row["canonical_governorate"] for row in rows if not row["covered"]]
    included = [
        row["canonical_governorate"] for row in rows if row["included_in_product"]
    ]
    if missing != ["Damietta"] or len(included) != 26:
        raise RuntimeError(f"Expected only Damietta uncovered; found {missing}")

    result = {
        "audit_name": "CAMS Global spatial support joined by CAPMAS governorate code",
        "status": "PASS_26_GOVERNORATES_EXCLUDING_DAMIETTA",
        "capmas_polygon_count": len(features),
        "application_governorate_count": len(GOVERNORATES),
        "one_to_one_crosswalk_verified": True,
        "grid": grid_info,
        "cams_netcdf_files": [
            {"file": path.name, "sha256": sha256(path)} for path in run_files
        ],
        "covered_governorates": len(included),
        "uncovered_governorates": missing,
        "no_outside_cell_substitution": True,
        "governorates": rows,
    }
    OUT_JSON.write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    lines = [
        "# CAPMAS-code CAMS spatial support audit",
        "",
        f"- Status: {result['status']}",
        f"- CAPMAS polygons: {len(features)}",
        f"- One-to-one code crosswalk: {result['one_to_one_crosswalk_verified']}",
        f"- CAMS grid: {grid_info['shape_lat_lon'][0]} × {grid_info['shape_lat_lon'][1]} at 0.4°",
        f"- Covered: {len(included)}/27",
        f"- Excluded without substitution: {', '.join(missing)}",
        "",
        "| CAPMAS code | Raw polygon name | Canonical name | Grid centres | Included |",
        "|---:|---|---|---:|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['capmas_governorate_code']} | {row['capmas_name_raw']} | "
            f"{row['canonical_governorate']} | {row['inside_grid_cell_centres']} | "
            f"{'Yes' if row['included_in_product'] else 'No'} |"
        )
    lines.extend(
        [
            "",
            "Names are normalized only for a deterministic code-based crosswalk. Geometry support is computed on the original CAPMAS polygons; no adjacent/outside cell was substituted for Damietta.",
            "",
        ]
    )
    OUT_MD.write_text(chr(10).join(lines), encoding="utf-8")
    print("CAPMAS_CODE_SPATIAL_SUPPORT_AUDIT_PASS")
    print("CROSSWALK=27/27")
    print(f"GRID_SUPPORTED={len(included)}/27")
    print(f"EXCLUDED={missing}")
    print(f"JSON={OUT_JSON}")
    print(f"MARKDOWN={OUT_MD}")


if __name__ == "__main__":
    main()
