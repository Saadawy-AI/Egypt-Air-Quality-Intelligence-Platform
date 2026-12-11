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
import xarray as xr

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = (
    ROOT / "data" / "staging" / "research" / "cams_global_analysis_2026_pilot_20261116"
)
DATASET = "cams-global-atmospheric-composition-forecasts"
DATE = "2026-11-16"
TIMES = ["00:00", "06:00", "12:00", "18:00"]
AREA = [32.2, 24.0, 21.5, 37.0]
VARIABLES = ["particulate_matter_2.5um", "particulate_matter_10um"]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=False)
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
        print("SECRET_RETRIEVAL_FAILED", p.returncode)
        return 10
    try:
        encoded = json.loads(p.stdout).get("value")
        if not encoded:
            print("SECRET_RESPONSE_INVALID")
            return 11
        token = base64.b64decode(encoded).decode("utf-8")
    except Exception as e:
        print("SECRET_PARSE_FAILED", type(e).__name__)
        return 12
    finally:
        p.stdout = ""
        p.stderr = ""
    try:
        client = cdsapi.Client(
            url="https://ads.atmosphere.copernicus.eu/api", key=token, quiet=True
        )
        del token
        print("ADS_AUTHENTICATION: SUCCESS", flush=True)
        zip_path = OUT / "cams_global_analysis_pm25_pm10_egypt_2026-11-16.zip"
        request = {
            "variable": VARIABLES,
            "date": DATE,
            "time": TIMES,
            "leadtime_hour": "0",
            "type": "analysis",
            "area": AREA,
            "data_format": "netcdf_zip",
        }
        print(f"REQUEST_START: {DATASET} | {DATE} | {VARIABLES}", flush=True)
        client.retrieve(DATASET, request).download(str(zip_path))
        with zipfile.ZipFile(zip_path) as zf:
            if zf.testzip() is not None:
                raise ValueError("ZIP integrity check failed")
            members = [n for n in zf.namelist() if n.lower().endswith(".nc")]
            if len(members) != 1:
                raise ValueError(f"Expected one NetCDF member, got {len(members)}")
            nc_path = OUT / pathlib.Path(members[0]).name
            with zf.open(members[0]) as src, open(nc_path, "wb") as dst:
                while True:
                    block = src.read(1024 * 1024)
                    if not block:
                        break
                    dst.write(block)
        ds = xr.open_dataset(nc_path)
        ts_name = (
            "valid_time"
            if "valid_time" in ds.coords
            else ("time" if "time" in ds.coords else None)
        )
        if not ts_name:
            raise ValueError(f"No valid time coordinate. coords={list(ds.coords)}")
        ts = np.asarray(ds[ts_name].values).astype("datetime64[ns]")
        if len(ts) != 4 or len(np.unique(ts)) != 4:
            raise ValueError(f"Unexpected timestamps: {ts}")
        vars_found = list(ds.data_vars)
        print("DATA_VARIABLES:", vars_found, flush=True)
        print("TIME_COORD:", ts_name, "TIMESTAMPS:", [str(x) for x in ts], flush=True)
        stats = {}
        for key in vars_found:
            a = np.asarray(ds[key].values)
            finite = a[np.isfinite(a)]
            stats[key] = {
                "shape": list(a.shape),
                "units": ds[key].attrs.get("units"),
                "finite_values": int(finite.size),
                "missing_values": int(a.size - finite.size),
                "min_ug_m3": float(finite.min() * 1e9) if finite.size else None,
                "mean_ug_m3": float(finite.mean() * 1e9) if finite.size else None,
                "max_ug_m3": float(finite.max() * 1e9) if finite.size else None,
            }
        coords = {
            k: {
                "min": float(ds[k].min()),
                "max": float(ds[k].max()),
                "count": int(ds[k].size),
            }
            for k in ("latitude", "longitude")
            if k in ds.coords
        }
        manifest = {
            "status": "RESEARCH_STAGING_ONLY_NOT_BRONZE_NOT_GOLD_NOT_PRODUCTION",
            "dataset": DATASET,
            "product_type": "analysis",
            "date_utc": DATE,
            "times_utc": TIMES,
            "leadtime_hour": "0",
            "native_analysis_frequency": "6-hourly",
            "horizontal_resolution_degrees": 0.4,
            "area_n_w_s_e": AREA,
            "variables": stats,
            "timestamps": [str(x) for x in ts],
            "coordinates": coords,
            "zip_bytes": zip_path.stat().st_size,
            "netcdf_bytes": nc_path.stat().st_size,
            "zip_sha256": sha256(zip_path),
            "netcdf_sha256": sha256(nc_path),
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "limitations": [
                "CAMS Global analysis is a separate model/source cohort from CAMS EAC4 reanalysis.",
                "Analysis is model output, not ground-monitor observation.",
                "No training or production publication performed.",
            ],
        }
        ds.close()
        (OUT / "manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        print("PILOT_SUCCESS", flush=True)
        print("OUTPUT:", str(OUT), flush=True)
        return 0
    except Exception as e:
        print("PILOT_FAILED:", type(e).__name__, str(e)[:500], flush=True)
        return 20
    finally:
        try:
            del client
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
