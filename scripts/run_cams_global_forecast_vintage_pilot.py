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
    / "cams_global_forecast_vintage_pilot_20261101_20261114"
)
DATASET = "cams-global-atmospheric-composition-forecasts"
START = date(2026, 11, 1)
END = date(2026, 11, 14)
TIMES = ["00:00", "12:00"]
LEADS = [str(x) for x in range(0, 121)]
AREA = [32.2, 24.0, 21.5, 37.0]
VARIABLES = [
    "particulate_matter_2.5um",
    "particulate_matter_10um",
    "2m_temperature",
    "2m_dewpoint_temperature",
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
    "surface_pressure",
    "relative_humidity",
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def get_token():
    cli = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\databricks.exe")
    p = subprocess.run(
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
    if p.returncode:
        raise RuntimeError(f"ADS secret retrieval failed: {p.stderr[:300]}")
    value = json.loads(p.stdout).get("value")
    if not value:
        raise RuntimeError("ADS token missing in secret response")
    return base64.b64decode(value).decode("utf-8")


def main():
    if OUT.exists() and any(OUT.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty directory: {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    token = get_token()
    try:
        client = cdsapi.Client(
            url="https://ads.atmosphere.copernicus.eu/api", key=token, quiet=True
        )
    finally:
        del token
    print("ADS_AUTHENTICATION: SUCCESS", flush=True)
    artifacts = []
    summaries = []
    day = START
    total = ((END - START).days + 1) * len(TIMES)
    index = 0
    while day <= END:
        for cycle in TIMES:
            index += 1
            day_text = day.isoformat()
            stem = f"cams_global_forecast_{day_text}_{cycle[:2]}utc"
            zip_path = OUT / f"{stem}.zip"
            request = {
                "variable": VARIABLES,
                "date": day_text,
                "time": cycle,
                "leadtime_hour": LEADS,
                "type": "forecast",
                "area": AREA,
                "data_format": "netcdf_zip",
            }
            print(f"REQUEST {index}/{total}: {day_text} {cycle}", flush=True)
            result = client.retrieve(DATASET, request)
            result.download(str(zip_path))
            if not zipfile.is_zipfile(zip_path):
                raise RuntimeError(f"Invalid ZIP for {day_text} {cycle}")
            with zipfile.ZipFile(zip_path) as archive:
                bad = archive.testzip()
                if bad:
                    raise RuntimeError(f"ZIP integrity failure: {bad}")
                members = [
                    n for n in archive.namelist() if n.lower().endswith((".nc", ".nc4"))
                ]
                if not members:
                    raise RuntimeError(f"No NetCDF member for {day_text} {cycle}")
                for member_index, member in enumerate(members):
                    nc_path = OUT / f"{stem}_{member_index:02d}.nc"
                    with archive.open(member) as src, nc_path.open("wb") as dst:
                        while True:
                            block = src.read(1024 * 1024)
                            if not block:
                                break
                            dst.write(block)
                    with xr.open_dataset(nc_path) as ds:
                        summary = {
                            "file": nc_path.name,
                            "dims": {k: int(v) for k, v in ds.sizes.items()},
                            "coords": list(ds.coords),
                            "variables": {},
                        }
                        for name in ds.data_vars:
                            a = np.asarray(ds[name].values)
                            finite = a[np.isfinite(a)]
                            summary["variables"][name] = {
                                "dims": list(ds[name].dims),
                                "shape": list(a.shape),
                                "units": ds[name].attrs.get("units"),
                                "finite_values": int(finite.size),
                                "missing_values": int(a.size - finite.size),
                            }
                        summaries.append(summary)
                    artifacts.append(
                        {
                            "date": day_text,
                            "initialization_time_utc": cycle,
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
            day += timedelta(days=0) if cycle != TIMES[-1] else timedelta(days=1)
    manifest = {
        "status": "RESEARCH_ONLY_RAW_FORECAST_VINTAGE_NOT_GROUND_TRUTH",
        "dataset": DATASET,
        "product_type": "forecast",
        "period_start_utc": START.isoformat(),
        "period_end_utc": END.isoformat(),
        "initialization_cycles_utc": TIMES,
        "lead_hours_requested": list(map(int, LEADS)),
        "area_n_w_s_e": AREA,
        "variables_requested": VARIABLES,
        "horizontal_resolution_degrees": 0.4,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "request_count": total,
        "artifacts": artifacts,
        "dataset_summaries": summaries,
        "limitations": [
            "CAMS forecast values are model output, not independent ground-monitor observations.",
            "This cohort is separate from CAMS EAC4 reanalysis and OpenAQ station observations.",
            "ADS retrieval time is recorded; provider publication/availability time is not yet independently verified.",
            "This pilot does not establish operational point-in-time eligibility.",
        ],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"PILOT_SUCCESS: {len(artifacts)} artifacts", flush=True)
    print(f"OUTPUT: {OUT}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"PILOT_FAILED: {type(exc).__name__}: {str(exc)[:1000]}", flush=True)
        raise
