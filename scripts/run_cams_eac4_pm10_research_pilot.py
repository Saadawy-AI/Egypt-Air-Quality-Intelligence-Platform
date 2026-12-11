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

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "staging" / "research" / "cams_eac4_pm10_pilot_20250115_egypt"
DATASET = "cams-global-reanalysis-eac4"
REQUEST = {
    "variable": ["particulate_matter_10um"],
    "date": ["2025-01-15/2025-01-15"],
    "time": ["00:00", "03:00", "06:00", "09:00", "12:00", "15:00", "18:00", "21:00"],
    "area": [32.2, 24.0, 21.5, 37.0],
    "data_format": "netcdf_zip",
}


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=False)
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
        import cdsapi
        import numpy as np
        import pandas as pd
        import xarray as xr

        client = cdsapi.Client(
            url="https://ads.atmosphere.copernicus.eu/api", key=token, quiet=True
        )
        del token
        zpath = OUT / "cams_eac4_pm10_egypt_20250115.zip"
        ncpath = OUT / "cams_eac4_pm10_egypt_20250115.nc"
        print("PM10_ADS_AUTH: SUCCESS")
        client.retrieve(DATASET, REQUEST).download(str(zpath))
        with zipfile.ZipFile(zpath) as zf:
            if zf.testzip() is not None:
                raise ValueError("zip integrity failure")
            members = [n for n in zf.namelist() if n.lower().endswith(".nc")]
            if len(members) != 1:
                raise ValueError("unexpected NetCDF member count")
            with zf.open(members[0]) as src, open(ncpath, "wb") as dst:
                while True:
                    b = src.read(1024 * 1024)
                    if not b:
                        break
                    dst.write(b)
        ds = xr.open_dataset(ncpath)
        candidates = [v for v in ds.data_vars if "pm10" in v.lower()]
        if len(candidates) != 1:
            raise ValueError(
                f"PM10 variable not uniquely identified: {list(ds.data_vars)}"
            )
        name = candidates[0]
        da = ds[name]
        units = da.attrs.get("units")
        if units not in ("kg m**-3", "kg m-3", "kg m^-3"):
            raise ValueError(f"unexpected PM10 units: {units}")
        times = pd.DatetimeIndex(pd.to_datetime(ds["valid_time"].values))
        expected = pd.date_range("2025-01-15 00:00", "2025-01-15 21:00", freq="3h")
        missing = expected.difference(times)
        unexpected = times.difference(expected)
        vals = np.asarray(da.values)
        valid = vals[np.isfinite(vals)]
        if len(missing) or len(unexpected) or times.has_duplicates or not valid.size:
            raise ValueError(
                f"time/value validation failed missing={len(missing)} unexpected={len(unexpected)}"
            )
        dims = {k: int(v) for k, v in ds.sizes.items()}
        coords = {
            k: {
                "min": float(ds[k].min()),
                "max": float(ds[k].max()),
                "count": int(ds[k].size),
            }
            for k in ("latitude", "longitude")
        }
        ds.close()
        manifest = {
            "status": "RESEARCH_STAGING_ONLY_NOT_BRONZE_NOT_GOLD_NOT_PRODUCTION",
            "dataset": DATASET,
            "variable_request": "particulate_matter_10um",
            "netcdf_variable": name,
            "source_units": units,
            "derived_units": "ug m-3",
            "conversion_factor": 1e9,
            "date_utc": "2025-01-15",
            "times_utc": [str(x) + "Z" for x in times],
            "timestamp_count": len(times),
            "missing_timestamps": len(missing),
            "unexpected_timestamps": len(unexpected),
            "duplicate_timestamps": int(times.has_duplicates),
            "dimensions": dims,
            "coordinates": coords,
            "grid_time_values": int(vals.size),
            "missing_grid_time_values": int(vals.size - valid.size),
            "pm10_ug_m3_min": float(valid.min() * 1e9),
            "pm10_ug_m3_mean": float(valid.mean() * 1e9),
            "pm10_ug_m3_max": float(valid.max() * 1e9),
            "zip_bytes": zpath.stat().st_size,
            "netcdf_bytes": ncpath.stat().st_size,
            "zip_sha256": sha(zpath),
            "netcdf_sha256": sha(ncpath),
            "archive_member": members[0],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "validation": "PASSED",
        }
        (OUT / "manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        print("PM10_VARIABLE:", name, "UNITS:", units)
        print(
            "TIMESTAMPS:",
            len(times),
            "GRID_VALUES:",
            vals.size,
            "MISSING:",
            len(missing),
        )
        print(
            "GRID_PM10_UG_M3_MIN_MEAN_MAX:",
            round(manifest["pm10_ug_m3_min"], 4),
            round(manifest["pm10_ug_m3_mean"], 4),
            round(manifest["pm10_ug_m3_max"], 4),
        )
        print("OUTPUT:", str(OUT))
        print("PM10_ADS_PILOT_SUCCESS")
        return 0
    except Exception as e:
        print("PM10_ADS_PILOT_FAILED:", type(e).__name__, str(e)[:240])
        return 20
    finally:
        try:
            del client
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
