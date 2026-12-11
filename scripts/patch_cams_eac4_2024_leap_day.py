from __future__ import annotations
import base64
import hashlib
import json
import os
import pathlib
import subprocess
import zipfile
from datetime import datetime, timezone
import cdsapi
import numpy as np
import pandas as pd
import xarray as xr

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data/staging/research/cams_eac4_2024_leap_day_patch_20240229"
AREA = [32.2, 24.0, 21.5, 37.0]
TIMES = ["00:00", "03:00", "06:00", "09:00", "12:00", "15:00", "18:00", "21:00"]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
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
    )
    if p.returncode:
        raise RuntimeError("ADS credential retrieval failed")
    try:
        enc = json.loads(p.stdout).get("value")
        if not enc:
            raise RuntimeError("ADS credential response invalid")
        token = base64.b64decode(enc).decode("utf-8")
    finally:
        p.stdout = ""
        p.stderr = ""
    client = cdsapi.Client(
        url="https://ads.atmosphere.copernicus.eu/api", key=token, quiet=True
    )
    del token
    try:
        zpath = OUT / "cams_eac4_pm25_pm10_egypt_2024-02-29.zip"
        ncpath = OUT / "cams_eac4_pm25_pm10_egypt_2024-02-29.nc"
        request = {
            "variable": ["particulate_matter_2.5um", "particulate_matter_10um"],
            "date": ["2024-02-29/2024-02-29"],
            "time": TIMES,
            "area": AREA,
            "data_format": "netcdf_zip",
        }
        print("REQUEST_START 2024-02-29 PM2.5+PM10", flush=True)
        client.retrieve("cams-global-reanalysis-eac4", request).download(str(zpath))
        with zipfile.ZipFile(zpath) as archive:
            if archive.testzip() is not None:
                raise ValueError("ZIP integrity failure")
            members = [
                name for name in archive.namelist() if name.lower().endswith(".nc")
            ]
            if len(members) != 1:
                raise ValueError(f"Unexpected NetCDF member count {len(members)}")
            with archive.open(members[0]) as src, open(ncpath, "wb") as dst:
                while True:
                    block = src.read(1024 * 1024)
                    if not block:
                        break
                    dst.write(block)
        with xr.open_dataset(ncpath) as ds:
            timestamps = pd.DatetimeIndex(pd.to_datetime(ds.valid_time.values))
            expected = pd.date_range("2024-02-29", periods=8, freq="3h")
            if (
                len(timestamps) != 8
                or timestamps.has_duplicates
                or len(expected.difference(timestamps))
                or len(timestamps.difference(expected))
            ):
                raise ValueError("Leap-day timestamp coverage mismatch")
            stats = {}
            for name in ("pm2p5", "pm10"):
                if name not in ds.data_vars:
                    raise ValueError(f"Missing {name}")
                da = ds[name]
                if da.attrs.get("units") != "kg m**-3":
                    raise ValueError(f"Unexpected {name} units")
                values = np.asarray(da.values)
                finite = values[np.isfinite(values)]
                if not finite.size or finite.size != values.size:
                    raise ValueError(f"Missing/nonfinite values for {name}")
                stats[name] = {
                    "units": da.attrs.get("units"),
                    "dimensions": list(da.dims),
                    "shape": list(values.shape),
                    "finite_values": int(finite.size),
                    "min_ug_m3": float(finite.min() * 1e9),
                    "mean_ug_m3": float(finite.mean() * 1e9),
                    "max_ug_m3": float(finite.max() * 1e9),
                }
            coords = {
                name: {
                    "min": float(ds[name].min()),
                    "max": float(ds[name].max()),
                    "count": int(ds[name].size),
                }
                for name in ("latitude", "longitude")
            }
            dimensions = {key: int(value) for key, value in ds.sizes.items()}
        manifest = {
            "status": "RESEARCH_PATCH_ONLY",
            "dataset": "cams-global-reanalysis-eac4",
            "date": "2024-02-29",
            "variables": stats,
            "timestamp_count": len(timestamps),
            "expected_timestamp_count": 8,
            "missing_timestamps": 0,
            "duplicate_timestamps": False,
            "dimensions": dimensions,
            "coordinates": coords,
            "area_n_w_s_e": AREA,
            "resolution_degrees": 0.75,
            "zip_sha256": sha(zpath),
            "netcdf_sha256": sha(ncpath),
            "zip_bytes": zpath.stat().st_size,
            "netcdf_bytes": ncpath.stat().st_size,
            "archive_member": members[0],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "validation": "PASSED",
        }
        (OUT / "manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        (OUT / "PATCH_SUCCESS.txt").write_text(
            "2024-02-29 PM2.5 and PM10 patch validated.", encoding="utf-8"
        )
        print("LEAP_DAY_PATCH_SUCCESS", stats, "output", OUT, flush=True)
    finally:
        del client


if __name__ == "__main__":
    main()
