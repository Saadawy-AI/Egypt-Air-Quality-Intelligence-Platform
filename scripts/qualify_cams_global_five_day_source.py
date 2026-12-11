from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import zipfile
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import xarray as xr
from shapely import contains_xy
from shapely.geometry import shape
import cdsapi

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
OUT = (
    ROOT / "data/staging/research/cams_global_forecast_source_qualification_20261201_v1"
)
GEOJSON = ROOT / "data/reference/geography/capmas_governorates_2017.geojson"
DATASET = "cams-global-atmospheric-composition-forecasts"
TARGET_DATE = date(2026, 12, 1)
TIMES = ["00:00", "12:00"]
LEADS = [str(hour) for hour in range(0, 121)]
AREA = [32.2, 24.0, 21.5, 37.0]  # north, west, south, east
VARIABLES = [
    "particulate_matter_2.5um",
    "particulate_matter_10um",
    "2m_temperature",
    "2m_dewpoint_temperature",
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
    "surface_pressure",
]
REQUIRED_DATA_VARS = ["pm2p5", "pm10", "t2m", "d2m", "u10", "v10", "sp"]
CAIRO = ZoneInfo("Africa/Cairo")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def get_ads_token() -> str:
    cli = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\databricks.exe")
    result = subprocess.run(
        [
            cli,
            "secrets",
            "get-secret",
            "eaqi-ads-kv",
            "ADS-API-TOKEN",
            "--profile",
            "EAQI",
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        message = (result.stderr or result.stdout or "no diagnostic")[:500]
        raise RuntimeError(
            f"ADS credential retrieval failed (exit={result.returncode}): {message}"
        )
    encoded = json.loads(result.stdout).get("value")
    if not encoded:
        raise RuntimeError("ADS token secret returned no value")
    return base64.b64decode(encoded).decode("utf-8")


def local_time_text(value: np.datetime64) -> str:
    ts = np.datetime_as_string(value, unit="s")
    parsed = datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)
    return parsed.astimezone(CAIRO).isoformat()


def full_local_period_dates(valid_utc: set[str]) -> list[dict]:
    local_days = []
    for offset in range(-1, 8):
        d = TARGET_DATE + timedelta(days=offset)
        windows = {
            "morning": (6, 12),
            "midday": (12, 18),
            "evening_night": (18, 30),
        }
        checks = {}
        for period, (start_hour, end_hour) in windows.items():
            stamps = []
            for h in range(start_hour, end_hour):
                day_shift, hour = divmod(h, 24)
                local_dt = datetime.combine(
                    d + timedelta(days=day_shift), datetime.min.time(), tzinfo=CAIRO
                ).replace(hour=hour)
                utc_dt = local_dt.astimezone(timezone.utc)
                stamps.append(utc_dt.strftime("%Y-%m-%dT%H:%M:%S"))
            checks[period] = all(stamp in valid_utc for stamp in stamps)
        local_days.append(
            {
                "date_cairo": d.isoformat(),
                "periods_complete": checks,
                "complete_day": all(checks.values()),
            }
        )
    return local_days


def main() -> int:
    if OUT.exists() and any(OUT.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty directory: {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    token = get_ads_token()
    try:
        client = cdsapi.Client(
            url="https://ads.atmosphere.copernicus.eu/api",
            key=token,
            quiet=True,
        )
    finally:
        del token

    geo = json.loads(GEOJSON.read_text(encoding="utf-8"))
    polygons = [
        {
            "name": feature["properties"].get("Gov_name"),
            "geometry": shape(feature["geometry"]),
        }
        for feature in geo["features"]
    ]
    artifacts = []
    run_results = []
    grid_ref = None
    spatial_cells = None

    for cycle in TIMES:
        cycle_tag = cycle.replace(":", "")
        request = {
            "variable": VARIABLES,
            "date": TARGET_DATE.isoformat(),
            "time": [cycle],
            "leadtime_hour": LEADS,
            "type": "forecast",
            "area": AREA,
            "data_format": "netcdf_zip",
        }
        stem = f"cams_global_{TARGET_DATE.isoformat()}_{cycle_tag}_h000_h120"
        zip_path = OUT / f"{stem}.zip"
        request_started = utc_now()
        print(f"REQUEST_START cycle={cycle} lead_count={len(LEADS)}", flush=True)
        client.retrieve(DATASET, request).download(str(zip_path))
        response_received = utc_now()

        if not zipfile.is_zipfile(zip_path):
            raise RuntimeError(f"Invalid ADS ZIP for cycle {cycle}")
        with zipfile.ZipFile(zip_path) as archive:
            bad = archive.testzip()
            if bad:
                raise RuntimeError(f"ZIP integrity failure for {cycle}: {bad}")
            members = [
                m for m in archive.namelist() if m.lower().endswith((".nc", ".nc4"))
            ]
            if len(members) != 1:
                raise RuntimeError(
                    f"Expected exactly one NetCDF for {cycle}; found {members}"
                )
            nc_path = OUT / f"{stem}.nc"
            with archive.open(members[0]) as source, nc_path.open("wb") as target:
                while True:
                    block = source.read(1024 * 1024)
                    if not block:
                        break
                    target.write(block)

        with xr.open_dataset(nc_path, decode_timedelta=True) as ds:
            missing = [name for name in REQUIRED_DATA_VARS if name not in ds.data_vars]
            if missing:
                raise RuntimeError(f"Missing required variables for {cycle}: {missing}")
            leads = (
                np.rint(np.asarray(ds.forecast_period.values) / np.timedelta64(1, "h"))
                .astype(int)
                .tolist()
            )
            if leads != list(range(0, 121)):
                raise RuntimeError(
                    f"Expected hourly leads 0..120 for {cycle}, found {leads[:10]}...{leads[-10:]} (n={len(leads)})"
                )
            refs = np.asarray(ds.forecast_reference_time.values).reshape(-1)
            if len(refs) != 1:
                raise RuntimeError(
                    f"Expected one initialization time for {cycle}, found {len(refs)}"
                )
            ref_text = np.datetime_as_string(refs[0], unit="s")
            valid = np.asarray(ds.valid_time.values).reshape(-1)
            valid_utc = {np.datetime_as_string(item, unit="s") for item in valid}
            if len(valid_utc) != 121:
                raise RuntimeError(
                    f"Expected 121 unique valid times for {cycle}, found {len(valid_utc)}"
                )

            lat = np.asarray(ds.latitude.values, dtype=float)
            lon = np.asarray(ds.longitude.values, dtype=float)
            grid = (tuple(lat.tolist()), tuple(lon.tolist()))
            if grid_ref is None:
                grid_ref = grid
            elif grid != grid_ref:
                raise RuntimeError("Grid changed between CAMS 00/12 UTC cycles")

            grid_lon, grid_lat = np.meshgrid(lon, lat)
            cells = {
                item["name"]: int(
                    contains_xy(item["geometry"], grid_lon, grid_lat).sum()
                )
                for item in polygons
            }
            if spatial_cells is None:
                spatial_cells = cells
            elif spatial_cells != cells:
                raise RuntimeError("Governorate-to-grid support changed between cycles")

            variable_stats = {}
            for name in ("pm2p5", "pm10"):
                values = np.asarray(ds[name].values, dtype=float)
                finite = values[np.isfinite(values)]
                unit = str(ds[name].attrs.get("units", ""))
                if unit != "kg m**-3":
                    raise RuntimeError(f"Unexpected {name} unit: {unit}")
                ug = finite * 1e9
                variable_stats[name] = {
                    "unit_native": unit,
                    "unit_reported": "ug m-3",
                    "finite_values": int(finite.size),
                    "missing_values": int(values.size - finite.size),
                    "negative_values": int(np.sum(finite < 0)),
                    "min_ug_m3": float(np.min(ug)),
                    "median_ug_m3": float(np.median(ug)),
                    "p99_ug_m3": float(np.quantile(ug, 0.99)),
                    "max_ug_m3": float(np.max(ug)),
                }
            for name in ("t2m", "d2m", "u10", "v10", "sp"):
                values = np.asarray(ds[name].values, dtype=float)
                variable_stats[name] = {
                    "unit_native": ds[name].attrs.get("units"),
                    "finite_values": int(np.isfinite(values).sum()),
                    "missing_values": int(values.size - np.isfinite(values).sum()),
                }

            full_days = full_local_period_dates(valid_utc)
            eligible_future = [
                item
                for item in full_days
                if item["complete_day"] and item["date_cairo"] > TARGET_DATE.isoformat()
            ]
            run_results.append(
                {
                    "cycle_utc": cycle,
                    "forecast_reference_time_utc": ref_text,
                    "forecast_lead_hours": [0, 120],
                    "forecast_lead_count": len(leads),
                    "valid_time_start_utc": min(valid_utc),
                    "valid_time_end_utc": max(valid_utc),
                    "valid_time_count": len(valid_utc),
                    "grid_shape_lat_lon": [len(lat), len(lon)],
                    "grid_resolution_degrees": 0.4,
                    "variable_stats": variable_stats,
                    "complete_local_dates_after_issue_date": eligible_future,
                    "complete_future_local_date_count": len(eligible_future),
                    "valid_hourly_timestamps_utc": sorted(valid_utc),
                }
            )

        artifacts.append(
            {
                "cycle_utc": cycle,
                "request_started_at_utc": request_started,
                "response_received_at_utc": response_received,
                "zip_file": zip_path.name,
                "zip_bytes": zip_path.stat().st_size,
                "zip_sha256": sha256(zip_path),
                "netcdf_file": nc_path.name,
                "netcdf_bytes": nc_path.stat().st_size,
                "netcdf_sha256": sha256(nc_path),
                "request": request,
            }
        )
        print(
            f"FILE_OK cycle={cycle} zip_bytes={zip_path.stat().st_size} sha256={sha256(zip_path)}",
            flush=True,
        )

    missing_governorates = [name for name, count in spatial_cells.items() if count == 0]
    included_governorates = [name for name, count in spatial_cells.items() if count > 0]
    if len(included_governorates) != 26 or missing_governorates != ["Damietta"]:
        raise RuntimeError(
            f"Expected 26 supported governorates, only Damietta excluded; got {len(included_governorates)} and {missing_governorates}"
        )

    manifest = {
        "audit_name": "CAMS Global five-day hourly source qualification",
        "status": "CAMS_GLOBAL_SOURCE_STRUCTURALLY_QUALIFIED_RESEARCH_ONLY",
        "dataset": DATASET,
        "target_date_utc": TARGET_DATE.isoformat(),
        "initialization_cycles_utc": TIMES,
        "requested_lead_hours": [0, 120],
        "requested_lead_count": len(LEADS),
        "native_frequency": "hourly surface forecast fields",
        "variables_requested": VARIABLES,
        "area_n_w_s_e": AREA,
        "grid_resolution_degrees": 0.4,
        "retrieved_at_utc": utc_now(),
        "governorates_total": len(spatial_cells),
        "governorates_covered": len(included_governorates),
        "governorates_excluded": missing_governorates,
        "grid_centres_by_governorate": spatial_cells,
        "runs": run_results,
        "artifacts": artifacts,
        "availability_evidence": {
            "source": "ECMWF CAMS Global documentation",
            "00_utc_cycle_guaranteed_available_by_utc": "10:00",
            "12_utc_cycle_guaranteed_available_by_utc": "22:00",
            "status": "documented_schedule_only_not_run_response_bound",
            "actual_provider_availability_verified": False,
            "ads_non_time_critical_service_caveat": True,
        },
        "semantics": {
            "target_semantics": "forecast_pollutant_output",
            "ground_truth": False,
            "independent_station_validation": False,
            "point_in_time_training_eligible": False,
            "operational_forecast_eligible": False,
        },
        "limitations": [
            "CAMS values are model forecast output, not ground-monitor truth.",
            "Damietta is explicitly excluded per project scope because no 0.4-degree grid-cell centre lies inside its CAPMAS polygon.",
            "Forecast fields run only from lead 0 through lead 120 hours.",
            "The three-period definition includes an 18:00-06:00 overnight window; a 120-hour forecast cannot support five complete future Cairo calendar dates after the daily cycle becomes available.",
            "The official ADS availability times are documented guarantees, not exact response-bound availability timestamps for each downloaded run.",
            "A one-day two-cycle download qualifies request structure and variable/lead support, not seasonal forecast skill.",
            "The model-version identifier is not asserted unless explicitly exposed in the response metadata.",
        ],
    }
    raw = json.dumps(manifest, indent=2, allow_nan=False).encode("utf-8")
    (OUT / "qualification_manifest.json").write_bytes(raw)
    print("CAMS_GLOBAL_QUALIFICATION_COMPLETE")
    print(f"MANIFEST_SHA256={hashlib.sha256(raw).hexdigest()}")
    print(
        f"GOVERNORATE_COVERAGE={len(included_governorates)}/27 EXCLUDED={missing_governorates}"
    )
    for run in run_results:
        print(
            f"CYCLE={run['cycle_utc']} REF={run['forecast_reference_time_utc']} LEADS={run['forecast_lead_count']} VALID={run['valid_time_start_utc']}..{run['valid_time_end_utc']} FULL_FUTURE_CAIRO_DATES={run['complete_future_local_date_count']}"
        )
        for variable in ("pm2p5", "pm10"):
            print(f"  {variable}: {run['variable_stats'][variable]}")
    print(f"OUTPUT={OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
