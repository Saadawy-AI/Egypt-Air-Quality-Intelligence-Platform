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
from importlib.metadata import version

ROOT = pathlib.Path(
    r"D:\\Projects\\egypt_air_quality\\Egypt-Air-Quality-Intelligence-Platform"
)
OUT = ROOT / "data" / "staging" / "research" / "cams_eac4_ads_pilot_20250115_egypt"
OUT.mkdir(parents=True, exist_ok=False)
ZIP_PATH = OUT / "cams_eac4_pm25_egypt_20250115.zip"
NC_PATH = OUT / "cams_eac4_pm25_egypt_20250115.nc"
MANIFEST_PATH = OUT / "manifest.json"
DATASET = "cams-global-reanalysis-eac4"
REQUEST = {
    "variable": ["particulate_matter_2.5um"],
    "date": ["2025-01-15/2025-01-15"],
    "time": ["00:00", "03:00", "06:00", "09:00", "12:00", "15:00", "18:00", "21:00"],
    "area": [32.2, 24.0, 21.5, 37.0],
    "data_format": "netcdf_zip",
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    print("PILOT_SCOPE: 1 day | PM2.5 only | Egypt bounding box | EAC4")
    print("AUTH: retrieving ADS token in memory from Databricks secret scope")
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
    if p.returncode != 0:
        print("AUTH_SECRET_RETRIEVAL_FAILED; exit_code=", p.returncode)
        return 10
    try:
        obj = json.loads(p.stdout)
        encoded = obj.get("value")
        if not encoded:
            print("AUTH_SECRET_RESPONSE_INVALID")
            return 11
        token = base64.b64decode(encoded).decode("utf-8")
        if len(token) < 10:
            print("AUTH_SECRET_VALUE_INVALID")
            return 12
    except Exception as exc:
        print("AUTH_SECRET_PARSE_FAILED:", type(exc).__name__)
        return 13
    finally:
        p.stdout = ""
        p.stderr = ""

    try:
        import cdsapi
    except Exception:
        print("CDSAPI_INSTALL_REQUIRED")
        return 14

    try:
        client = cdsapi.Client(
            url="https://ads.atmosphere.copernicus.eu/api", key=token, quiet=True
        )
        del token
        print("ADS_CLIENT_INITIALIZED: SUCCESS")
        result = client.retrieve(DATASET, REQUEST)
        result.download(str(ZIP_PATH))
        print("ADS_DOWNLOAD: SUCCESS")
    except Exception as exc:
        print("ADS_DOWNLOAD_FAILED:", type(exc).__name__)
        return 20
    finally:
        try:
            del client
        except Exception:
            pass

    if not ZIP_PATH.exists() or ZIP_PATH.stat().st_size == 0:
        print("ZIP_VALIDATION_FAILED: missing_or_empty")
        return 21
    try:
        with zipfile.ZipFile(ZIP_PATH) as zf:
            bad = zf.testzip()
            members = [n for n in zf.namelist() if n.lower().endswith(".nc")]
            if bad or len(members) != 1:
                print("ZIP_VALIDATION_FAILED: corrupt_or_unexpected_members")
                return 22
            with zf.open(members[0]) as src, open(NC_PATH, "wb") as dst:
                while True:
                    block = src.read(1024 * 1024)
                    if not block:
                        break
                    dst.write(block)
    except Exception as exc:
        print("ZIP_EXTRACTION_FAILED:", type(exc).__name__)
        return 23

    try:
        import numpy as np
        import pandas as pd
        import xarray as xr

        ds = xr.open_dataset(NC_PATH)
        if "pm2p5" not in ds.data_vars or "valid_time" not in ds.coords:
            raise ValueError("required_variable_or_time_coordinate_missing")
        var = ds["pm2p5"]
        units = var.attrs.get("units")
        if units not in ("kg m**-3", "kg m-3", "kg m^-3"):
            raise ValueError("unexpected_source_units")
        times = pd.DatetimeIndex(pd.to_datetime(ds["valid_time"].values))
        expected = pd.date_range(
            "2025-01-15 00:00:00", "2025-01-15 21:00:00", freq="3h"
        )
        missing = expected.difference(times)
        unexpected = times.difference(expected)
        duplicates = times[times.duplicated()]
        raw = np.asarray(var.values)
        valid = raw[np.isfinite(raw)]
        factor = 1_000_000_000.0
        stats = {
            "variable": "pm2p5",
            "source_units": units,
            "derived_units": "ug m-3",
            "conversion_factor": factor,
            "valid_grid_time_values": int(valid.size),
            "missing_grid_time_values": int(raw.size - valid.size),
            "min_ug_m3": float(np.min(valid) * factor) if valid.size else None,
            "mean_ug_m3": float(np.mean(valid) * factor) if valid.size else None,
            "max_ug_m3": float(np.max(valid) * factor) if valid.size else None,
        }
        dimensions = {k: int(v) for k, v in ds.sizes.items()}
        coordinates = {
            k: {
                "min": float(ds[k].min()),
                "max": float(ds[k].max()),
                "count": int(ds[k].size),
            }
            for k in ("latitude", "longitude")
        }
        coordinate_spacing = {
            "latitude": float(abs(ds.latitude.values[1] - ds.latitude.values[0])),
            "longitude": float(abs(ds.longitude.values[1] - ds.longitude.values[0])),
        }
        ds.close()
        if len(missing) or len(unexpected) or len(duplicates):
            raise ValueError(
                f"temporal_validation_failed missing={len(missing)} unexpected={len(unexpected)} duplicates={len(duplicates)}"
            )
        if valid.size == 0:
            raise ValueError("no_valid_pm25_values")
        manifest = {
            "status": "RESEARCH_STAGING_ONLY_NOT_BRONZE_NOT_GOLD_NOT_PRODUCTION",
            "source": "Copernicus Atmosphere Data Store (ADS)",
            "dataset": DATASET,
            "request": REQUEST,
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "native_temporal_resolution": "3-hourly",
            "spatial_resolution_degrees": 0.75,
            "archive_member": members[0],
            "dimensions": dimensions,
            "coordinates": coordinates,
            "coordinate_spacing_degrees": coordinate_spacing,
            "expected_timestamps_utc": [t.isoformat() for t in expected],
            "actual_timestamps_utc": [t.isoformat() for t in times],
            "missing_timestamps": len(missing),
            "unexpected_timestamps": len(unexpected),
            "duplicate_timestamps": len(duplicates),
            "statistics": stats,
            "zip_bytes": ZIP_PATH.stat().st_size,
            "netcdf_bytes": NC_PATH.stat().st_size,
            "zip_sha256": sha256(ZIP_PATH),
            "netcdf_sha256": sha256(NC_PATH),
            "cdsapi_version": version("cdsapi"),
            "validation": "PASSED",
        }
        MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print("NETCDF_VALIDATION: PASSED")
        print(
            "TIMESTAMPS:",
            len(times),
            "| MISSING:",
            len(missing),
            "| DUPLICATES:",
            len(duplicates),
        )
        print("GRID_DIMENSIONS:", json.dumps({k: int(v) for k, v in var.sizes.items()}))
        print(
            "PM25_UG_M3_MIN_MEAN_MAX:",
            round(stats["min_ug_m3"], 4),
            round(stats["mean_ug_m3"], 4),
            round(stats["max_ug_m3"], 4),
        )
        print(
            "ZIP_BYTES:",
            ZIP_PATH.stat().st_size,
            "| NETCDF_BYTES:",
            NC_PATH.stat().st_size,
        )
        print("ZIP_SHA256:", manifest["zip_sha256"])
        print("NETCDF_SHA256:", manifest["netcdf_sha256"])
        print("STAGING_PATH:", str(OUT))
        print("PILOT_STATUS: SUCCESS")
        return 0
    except Exception as exc:
        print("NETCDF_VALIDATION_FAILED:", type(exc).__name__, str(exc)[:240])
        return 30


if __name__ == "__main__":
    sys.exit(main())
