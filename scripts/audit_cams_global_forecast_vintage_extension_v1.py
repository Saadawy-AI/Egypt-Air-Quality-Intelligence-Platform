from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import xarray as xr
from shapely import contains_xy
from shapely.geometry import shape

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
DATA_DIR = (
    ROOT
    / "data/staging/research/cams_global_forecast_vintage_extension_20261118_20261201_v1"
)
GEOJSON = ROOT / "data/reference/geography/capmas_governorates_2017.geojson"
OUT_JSON = DATA_DIR / "forecast_vintage_qualification_audit.json"
OUT_MD = DATA_DIR / "FORECAST_VINTAGE_QUALIFICATION_AUDIT.md"
EXPECTED_LEADS = [0, 24, 48]


def native(value):
    return value.item() if isinstance(value, np.generic) else value


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    manifest_path = DATA_DIR / "manifest.json"
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    geo = json.loads(GEOJSON.read_text(encoding="utf-8"))
    polygons = [
        {
            "name": feature["properties"].get("Gov_name"),
            "geometry": shape(feature["geometry"]),
        }
        for feature in geo["features"]
    ]
    files = sorted(DATA_DIR.glob("*.nc"))
    if len(files) != 14:
        raise RuntimeError(f"Expected 14 NetCDF files, found {len(files)}")

    expected = {
        f"{date(2026, 11, 18) + timedelta(days=i)}T{hour}:00:00"
        for i in range(14)
        for hour in ("00", "12")
    }
    observed = set()
    grid_reference = None
    variable_metadata = {}
    file_audits = []
    all_pm_values = {"pm2p5": [], "pm10": []}

    for path in files:
        with xr.open_dataset(path, decode_timedelta=True) as ds:
            lat = np.asarray(ds.latitude.values, dtype=float)
            lon = np.asarray(ds.longitude.values, dtype=float)
            grid = (tuple(lat.tolist()), tuple(lon.tolist()))
            if grid_reference is None:
                grid_reference = grid
            elif grid != grid_reference:
                raise RuntimeError(f"Grid coordinates changed in {path.name}")

            refs = np.asarray(ds.forecast_reference_time.values).reshape(-1)
            leads = (
                np.rint(np.asarray(ds.forecast_period.values) / np.timedelta64(1, "h"))
                .astype(int)
                .tolist()
            )
            if leads != EXPECTED_LEADS:
                raise RuntimeError(f"Unexpected lead sequence in {path.name}: {leads}")
            if len(refs) != 2:
                raise RuntimeError(f"Expected two forecast cycles in {path.name}")

            required = ["pm2p5", "pm10", "t2m", "d2m", "u10", "v10", "sp"]
            missing = [name for name in required if name not in ds.data_vars]
            if missing:
                raise RuntimeError(f"Missing variables in {path.name}: {missing}")

            for ref in refs:
                stamp = np.datetime_as_string(ref, unit="s")
                observed.add(stamp)
            for name in required:
                attrs = ds[name].attrs
                variable_metadata.setdefault(
                    name,
                    {
                        key: attrs.get(key)
                        for key in [
                            "GRIB_paramId",
                            "GRIB_dataType",
                            "GRIB_shortName",
                            "GRIB_name",
                            "GRIB_units",
                            "GRIB_gridType",
                            "GRIB_Nx",
                            "GRIB_Ny",
                            "GRIB_iDirectionIncrementInDegrees",
                            "GRIB_jDirectionIncrementInDegrees",
                        ]
                    },
                )
                # NumPy scalar metadata must be normalized for strict JSON.
                variable_metadata[name] = {
                    key: native(value) for key, value in variable_metadata[name].items()
                }
            for name in all_pm_values:
                values = np.asarray(ds[name].values, dtype=float)
                finite = values[np.isfinite(values)]
                all_pm_values[name].extend(finite.ravel().tolist())
            file_audits.append(
                {
                    "file": path.name,
                    "netcdf_sha256": digest(path),
                    "dims": {key: int(value) for key, value in ds.sizes.items()},
                    "forecast_reference_times": [
                        np.datetime_as_string(value, unit="s") for value in refs
                    ],
                    "lead_hours": leads,
                    "global_attrs": {
                        key: ds.attrs.get(key)
                        for key in [
                            "GRIB_centre",
                            "GRIB_centreDescription",
                            "Conventions",
                        ]
                    },
                }
            )

    if observed != expected:
        raise RuntimeError(
            f"Initialization cycle coverage mismatch; missing={sorted(expected - observed)}, "
            f"unexpected={sorted(observed - expected)}"
        )
    if len(observed) != 28:
        raise RuntimeError(f"Expected 28 unique run cycles, found {len(observed)}")

    grid_lon, grid_lat = np.meshgrid(lon, lat)
    spatial_cells = {
        item["name"]: int(contains_xy(item["geometry"], grid_lon, grid_lat).sum())
        for item in polygons
    }
    missing_governorates = [name for name, count in spatial_cells.items() if count == 0]
    pm_stats = {}
    for name, values in all_pm_values.items():
        array = np.asarray(values, dtype=float)
        pm_stats[name] = {
            "finite_values": int(array.size),
            "min_kg_m3": float(np.min(array)),
            "mean_kg_m3": float(np.mean(array)),
            "max_kg_m3": float(np.max(array)),
            "negative_values": int(np.sum(array < 0)),
        }

    result = {
        "status": "PILOT_DATA_QUALIFIED_FOR_RESEARCH_TRAINING_ONLY",
        "dataset": manifest["dataset"],
        "source_manifest_sha256": manifest_sha,
        "period_utc": [manifest["period_start_utc"], manifest["period_end_utc"]],
        "forecast_cycles": manifest["initialization_cycles_utc"],
        "observed_initialization_cycle_count": len(observed),
        "lead_hours": EXPECTED_LEADS,
        "grid_shape_lat_lon": [len(lat), len(lon)],
        "grid_resolution_degrees": 0.4,
        "variables": variable_metadata,
        "pollutant_value_statistics": pm_stats,
        "spatial_cell_counts_by_governorate": spatial_cells,
        "governorates_with_grid_centres": sum(
            count > 0 for count in spatial_cells.values()
        ),
        "governorates_total": len(spatial_cells),
        "governorates_without_grid_centres": missing_governorates,
        "files": file_audits,
        "point_in_time_availability_verified": False,
        "independent_ground_truth_available": False,
        "operational_forecast_eligible": False,
        "limitations": [
            "CAMS forecast values are model output, not independent ground-monitor truth.",
            "The 0.4-degree grid has no cell centre inside one small governorate; no outside-cell value was substituted.",
            "Some governorates have only one or a few grid centres and therefore limited spatial representativeness.",
            "Provider publication/availability timestamps have not been independently verified.",
            "Fourteen-day cohort is still a short research cohort, not seasonal or operational validation.",
        ],
    }
    OUT_JSON.write_text(json.dumps(result, indent=2), encoding="utf-8")
    lines = [
        "# CAMS Global Forecast-vintage Qualification Audit",
        "",
        f"- Status: {result['status']}",
        f"- Period: {result['period_utc'][0]} to {result['period_utc'][1]}",
        f"- Forecast initialization cycles: {len(observed)} (00/12 UTC)",
        f"- Lead hours: {EXPECTED_LEADS}",
        f"- Grid: {len(lat)} × {len(lon)} at 0.4°",
        f"- Governorate spatial coverage: {result['governorates_with_grid_centres']}/{result['governorates_total']}",
        f"- Governorates without an in-polygon grid centre: {', '.join(missing_governorates) or 'None'}",
        "",
        "## Boundaries",
        "",
        "- Qualified for a bounded research training experiment only.",
        "- Not independent ground truth.",
        "- Point-in-time publication/availability not verified.",
        "- Operational forecast eligibility remains false.",
        "",
        "## Pollutant source metadata",
        "",
        "~~~json",
        json.dumps(variable_metadata, indent=2),
        "~~~",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print("FORECAST_VINTAGE_EXTENSION_AUDIT_SUCCESS")
    print(f"MANIFEST_SHA256={manifest_sha}")
    print(
        f"GOVERNORATE_COVERAGE={result['governorates_with_grid_centres']}/{result['governorates_total']}"
    )
    print(f"MISSING_GOVERNORATES={missing_governorates}")


if __name__ == "__main__":
    main()
