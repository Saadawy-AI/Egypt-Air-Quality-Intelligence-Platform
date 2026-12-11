from __future__ import annotations

import base64
import hashlib
import json
import os
import pathlib
import subprocess
import zipfile
from datetime import date, datetime, timedelta, timezone

import cdsapi
import numpy as np
import xarray as xr

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = (
    ROOT
    / "data"
    / "staging"
    / "research"
    / "cams_global_forecast_vintage_extension_20261118_20261201_v2"
)
DATASET = "cams-global-atmospheric-composition-forecasts"
START = date(2026, 11, 18)
END = date(2026, 12, 1)
TIMES = ["00:00", "12:00"]
LEADS = ["0", "24", "48"]
AREA = [32.2, 24.0, 21.5, 37.0]
VARIABLES = [
    "particulate_matter_2.5um",
    "particulate_matter_10um",
    "2m_temperature",
    "2m_dewpoint_temperature",
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
    "surface_pressure",
]


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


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
        raise RuntimeError(f"ADS secret retrieval failed (exit={result.returncode})")
    encoded = json.loads(result.stdout).get("value")
    if not encoded:
        raise RuntimeError("ADS token missing")
    return base64.b64decode(encoded).decode("utf-8")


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
    print("ADS_AUTHENTICATION: SUCCESS", flush=True)
    artifacts, summaries = [], []
    day = START
    total = (END - START).days + 1
    while day <= END:
        date_text = day.isoformat()
        stem = f"cams_global_forecast_{date_text}_00_12utc"
        zip_path = OUT / f"{stem}.zip"
        request = {
            "variable": VARIABLES,
            "date": date_text,
            "time": TIMES,
            "leadtime_hour": LEADS,
            "type": "forecast",
            "area": AREA,
            "data_format": "netcdf_zip",
        }
        print(
            f"REQUEST {len(artifacts) + 1}/{total}: {date_text}, cycles 00/12 UTC, leads 0/24/48",
            flush=True,
        )
        client.retrieve(DATASET, request).download(str(zip_path))
        if not zipfile.is_zipfile(zip_path):
            raise RuntimeError(f"Invalid ZIP for {date_text}")
        with zipfile.ZipFile(zip_path) as archive:
            bad = archive.testzip()
            if bad:
                raise RuntimeError(f"ZIP integrity failure: {bad}")
            members = [
                name
                for name in archive.namelist()
                if name.lower().endswith((".nc", ".nc4"))
            ]
            if not members:
                raise RuntimeError(f"No NetCDF member for {date_text}")
            for member_index, member in enumerate(members):
                nc_path = OUT / f"{stem}_{member_index:02d}.nc"
                with archive.open(member) as source, nc_path.open("wb") as target:
                    while True:
                        block = source.read(1024 * 1024)
                        if not block:
                            break
                        target.write(block)
                with xr.open_dataset(nc_path, decode_timedelta=True) as ds:
                    summary = {
                        "file": nc_path.name,
                        "dims": {key: int(value) for key, value in ds.sizes.items()},
                        "coordinates": list(ds.coords),
                        "variables": {},
                    }
                    for name in ds.data_vars:
                        values = np.asarray(ds[name].values)
                        finite = values[np.isfinite(values)]
                        summary["variables"][name] = {
                            "dims": list(ds[name].dims),
                            "shape": list(values.shape),
                            "units": ds[name].attrs.get("units"),
                            "finite_values": int(finite.size),
                            "missing_values": int(values.size - finite.size),
                        }
                    summaries.append(summary)
                artifacts.append(
                    {
                        "date": date_text,
                        "initialization_cycles_utc": TIMES,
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
                    f"  FILE_OK: {nc_path.name} ({nc_path.stat().st_size} bytes)",
                    flush=True,
                )
        day += timedelta(days=1)
    manifest = {
        "status": "RESEARCH_ONLY_RAW_FORECAST_VINTAGE_NOT_GROUND_TRUTH",
        "dataset": DATASET,
        "product_type": "forecast",
        "period_start_utc": START.isoformat(),
        "period_end_utc": END.isoformat(),
        "initialization_cycles_utc": TIMES,
        "lead_hours_requested": [0, 24, 48],
        "area_n_w_s_e": AREA,
        "variables_requested": VARIABLES,
        "horizontal_resolution_degrees": 0.4,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "request_count": total,
        "artifacts": artifacts,
        "dataset_summaries": summaries,
        "limitations": [
            "CAMS forecast fields are model output, not independent ground-monitor observations.",
            "This pilot is a distinct source cohort from CAMS EAC4 reanalysis and OpenAQ.",
            "Only 0/24/48-hour leads were requested for the 24h/48h ML research experiment.",
            "ADS retrieval time is recorded; provider publication/availability timestamps remain unverified.",
            "This cohort is not operationally qualified.",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        f"PILOT_SUCCESS: {len(artifacts)} NetCDF files from {total} daily requests",
        flush=True,
    )
    print(f"OUTPUT: {OUT}", flush=True)
    print(f"MANIFEST_SHA256: {sha256(OUT / 'manifest.json')}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"PILOT_FAILED: {type(exc).__name__}: {str(exc)[:1000]}", flush=True)
        raise
