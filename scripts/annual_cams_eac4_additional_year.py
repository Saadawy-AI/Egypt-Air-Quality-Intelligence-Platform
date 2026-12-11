from __future__ import annotations
import base64
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
import cdsapi
import numpy as np
import pandas as pd
import xarray as xr

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATASET = "cams-global-reanalysis-eac4"
AREA = [32.2, 24.0, 21.5, 37.0]
TIMES = ["00:00", "03:00", "06:00", "09:00", "12:00", "15:00", "18:00", "21:00"]
SINGLE = {
    "particulate_matter_1um": "pm1",
    "2m_temperature": "t2m",
    "2m_dewpoint_temperature": "d2m",
    "10m_u_component_of_wind": "u10",
    "10m_v_component_of_wind": "v10",
    "mean_sea_level_pressure": "msl",
    "dust_aerosol_optical_depth_550nm": "duaod550",
    "total_aerosol_optical_depth_550nm": "aod550",
}
GASES = {
    "carbon_monoxide": "co",
    "nitrogen_dioxide": "no2",
    "nitrogen_monoxide": "no",
    "ozone": "go3",
    "sulphur_dioxide": "so2",
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def main():
    if (
        len(sys.argv) != 3
        or sys.argv[1] not in ("2024", "2025")
        or sys.argv[2] not in ("single", "gases")
    ):
        print("Usage: annual_cams_eac4_additional_year.py 2024|2025 single|gases")
        return 2
    year = int(sys.argv[1])
    group = sys.argv[2]
    variables = SINGLE if group == "single" else GASES
    out = (
        ROOT
        / "data"
        / "staging"
        / "research"
        / f"cams_eac4_additional_{group}_annual_{year}"
    )
    out.mkdir(parents=True, exist_ok=True)
    cli = os.path.expandvars(
        r"%LOCALAPPDATA%\\Microsoft\\WinGet\\Links\\databricks.exe"
    )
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
    token = base64.b64decode(json.loads(p.stdout)["value"]).decode("utf-8")
    p.stdout = ""
    p.stderr = ""
    client = cdsapi.Client(
        url="https://ads.atmosphere.copernicus.eu/api", key=token, quiet=True
    )
    del token
    zp = out / f"cams_eac4_{group}_{year}_annual.zip"
    nc = out / f"cams_eac4_{group}_{year}_annual.nc"
    try:
        req = {
            "variable": list(variables),
            "date": [f"{year}-01-01/{year}-12-31"],
            "time": TIMES,
            "area": AREA,
            "data_format": "netcdf_zip",
        }
        if group == "gases":
            req["model_level"] = ["60"]
        print(
            "ANNUAL_REQUEST_START",
            year,
            group,
            "variables",
            ",".join(variables),
            flush=True,
        )
        client.retrieve(DATASET, req).download(str(zp))
        with zipfile.ZipFile(zp) as z:
            if z.testzip() is not None:
                raise ValueError("ZIP integrity failure")
            members = [n for n in z.namelist() if n.lower().endswith(".nc")]
            if len(members) != 1:
                raise ValueError(f"Expected one NetCDF member, got {len(members)}")
            with z.open(members[0]) as src, open(nc, "wb") as dst:
                for b in iter(lambda: src.read(1024 * 1024), b""):
                    dst.write(b)
        ds = xr.open_dataset(nc)
        ts = pd.DatetimeIndex(pd.to_datetime(ds.valid_time.values))
        expected = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
        expected = pd.DatetimeIndex(
            [d + pd.Timedelta(hours=h) for d in expected for h in range(0, 24, 3)]
        )
        if (
            ts.has_duplicates
            or len(ts) != len(expected)
            or len(expected.difference(ts))
            or len(ts.difference(expected))
        ):
            raise ValueError(
                f"Timestamp validation failed expected={len(expected)} actual={len(ts)} missing={len(expected.difference(ts))} extra={len(ts.difference(expected))} duplicates={ts.has_duplicates}"
            )
        if group == "gases" and (
            "model_level" not in ds.coords
            or list(np.asarray(ds.model_level.values).reshape(-1)) != [60]
        ):
            raise ValueError(
                f"Expected only model_level 60; got {ds.model_level.values}"
            )
        stats = {}
        for requested, actual in variables.items():
            if actual not in ds.data_vars:
                raise ValueError(f"Missing variable {actual}")
            da = ds[actual]
            a = np.asarray(da.values)
            v = a[np.isfinite(a)]
            if not v.size or v.size != a.size:
                raise ValueError(
                    f"{actual} has non-finite values {a.size - v.size}/{a.size}"
                )
            stats[actual] = {
                "requested_name": requested,
                "units": da.attrs.get("units"),
                "dimensions": list(da.dims),
                "shape": list(a.shape),
                "finite_values": int(v.size),
                "min": float(v.min()),
                "mean": float(v.mean()),
                "max": float(v.max()),
            }
        manifest = {
            "status": "RESEARCH_STAGING_ONLY_NOT_BRONZE_NOT_GOLD_NOT_PRODUCTION",
            "year": year,
            "group": group,
            "dataset": DATASET,
            "model_level": 60 if group == "gases" else None,
            "variables": stats,
            "native_cadence": "3-hourly",
            "timestamp_count": len(ts),
            "expected_timestamp_count": len(expected),
            "missing_timestamps": 0,
            "duplicate_timestamps": False,
            "dimensions": {k: int(v) for k, v in ds.sizes.items()},
            "coordinates": {
                n: {
                    "min": float(ds[n].min()),
                    "max": float(ds[n].max()),
                    "count": int(ds[n].size),
                }
                for n in ("latitude", "longitude")
            },
            "area_n_w_s_e": AREA,
            "resolution_degrees": 0.75,
            "zip_bytes": zp.stat().st_size,
            "netcdf_bytes": nc.stat().st_size,
            "zip_sha256": sha(zp),
            "netcdf_sha256": sha(nc),
            "archive_member": members[0],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "validation": "PASSED",
            "limitations": [
                "EAC4 is modeled reanalysis, not ground-monitor observations or operational forecasts.",
                "Gas fields are model-level-60 mass mixing ratios (kg/kg), not direct surface concentrations.",
                "Weather and AOD variables are covariates, not particulate mass targets.",
            ],
        }
        ds.close()
        (out / "manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        print(
            "ANNUAL_REQUEST_SUCCESS",
            year,
            group,
            "timestamps",
            len(ts),
            "bytes",
            manifest["zip_bytes"] + manifest["netcdf_bytes"],
            "output",
            out,
            flush=True,
        )
        return 0
    finally:
        del client


if __name__ == "__main__":
    sys.exit(main())
