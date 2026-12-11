from __future__ import annotations
import base64
import hashlib
import json
import os
import pathlib
import subprocess
import sys
from datetime import datetime, timezone
from importlib.metadata import version
import cdsapi

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "staging" / "research" / "cams_eac4_full_year_2025"
MONTHS = {
    "2025-01": ("2025-01-01", "2025-01-31"),
    "2025-02": ("2025-02-01", "2025-02-28"),
    "2025-03": ("2025-03-01", "2025-03-31"),
    "2025-04": ("2025-04-01", "2025-04-30"),
    "2025-05": ("2025-05-01", "2025-05-31"),
    "2025-06": ("2025-06-01", "2025-06-30"),
    "2025-07": ("2025-07-01", "2025-07-31"),
    "2025-08": ("2025-08-01", "2025-08-31"),
    "2025-09": ("2025-09-01", "2025-09-30"),
    "2025-10": ("2025-10-01", "2025-10-31"),
    "2025-11": ("2025-11-01", "2025-11-30"),
    "2025-12": ("2025-12-01", "2025-12-31"),
}
TIMES = ["00:00", "03:00", "06:00", "09:00", "12:00", "15:00", "18:00", "21:00"]
DATASET = "cams-global-reanalysis-eac4"
AREA = [32.2, 24.0, 21.5, 37.0]


def sha256(path):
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
        client = cdsapi.Client(
            url="https://ads.atmosphere.copernicus.eu/api", key=token, quiet=True
        )
        del token
        print("ADS_AUTHENTICATION: SUCCESS")
        manifests = []
        for month, (start, end) in MONTHS.items():
            folder = OUT / month
            folder.mkdir()
            zip_path = folder / f"cams_eac4_pm25_egypt_{month}.zip"
            nc_path = folder / f"cams_eac4_pm25_egypt_{month}.nc"
            request = {
                "variable": ["particulate_matter_2.5um"],
                "date": [f"{start}/{end}"],
                "time": TIMES,
                "area": AREA,
                "data_format": "netcdf_zip",
            }
            print(f"REQUEST_START: {month} ({start} to {end})", flush=True)
            try:
                client.retrieve(DATASET, request).download(str(zip_path))
                import zipfile

                with zipfile.ZipFile(zip_path) as zf:
                    if zf.testzip() is not None:
                        raise ValueError("ZIP integrity check failed")
                    members = [n for n in zf.namelist() if n.lower().endswith(".nc")]
                    if len(members) != 1:
                        raise ValueError("Unexpected NetCDF archive member count")
                    with zf.open(members[0]) as src, open(nc_path, "wb") as dst:
                        while True:
                            block = src.read(1024 * 1024)
                            if not block:
                                break
                            dst.write(block)
                import pandas as pd
                import xarray as xr
                import numpy as np

                ds = xr.open_dataset(nc_path)
                if "pm2p5" not in ds.data_vars or "valid_time" not in ds.coords:
                    raise ValueError("Expected pm2p5 / valid_time missing")
                da = ds["pm2p5"]
                units = da.attrs.get("units")
                if units != "kg m**-3":
                    raise ValueError(f"Unexpected units: {units}")
                ts = pd.DatetimeIndex(pd.to_datetime(ds.valid_time.values))
                expected = (
                    pd.date_range(start, end, freq="D")
                    .to_series()
                    .apply(
                        lambda d: pd.date_range(
                            d, d + pd.Timedelta(hours=21), freq="3h"
                        )
                    )
                )
                expected = pd.DatetimeIndex([x for seq in expected for x in seq])
                missing = expected.difference(ts)
                unexpected = ts.difference(expected)
                if len(missing) or len(unexpected) or ts.has_duplicates:
                    raise ValueError(
                        f"Temporal mismatch missing={len(missing)} unexpected={len(unexpected)} duplicates={ts.has_duplicates}"
                    )
                values = np.asarray(da.values)
                valid = values[np.isfinite(values)]
                if not valid.size:
                    raise ValueError("No valid PM2.5 grid values")
                manifest = {
                    "month": month,
                    "date_start_utc": start,
                    "date_end_utc": end,
                    "dataset": DATASET,
                    "variable": "pm2p5",
                    "source_units": units,
                    "native_cadence": "3-hourly",
                    "resolution_degrees": 0.75,
                    "area_n_w_s_e": AREA,
                    "times_requested_utc": TIMES,
                    "timestamp_count": int(len(ts)),
                    "expected_timestamp_count": int(len(expected)),
                    "missing_timestamps": int(len(missing)),
                    "unexpected_timestamps": int(len(unexpected)),
                    "duplicate_timestamps": int(ts.has_duplicates),
                    "dimensions": {k: int(v) for k, v in ds.sizes.items()},
                    "grid_time_values": int(values.size),
                    "missing_grid_time_values": int(values.size - valid.size),
                    "pm25_ug_m3_min": float(valid.min() * 1e9),
                    "pm25_ug_m3_mean": float(valid.mean() * 1e9),
                    "pm25_ug_m3_max": float(valid.max() * 1e9),
                    "zip_bytes": zip_path.stat().st_size,
                    "netcdf_bytes": nc_path.stat().st_size,
                    "zip_sha256": sha256(zip_path),
                    "netcdf_sha256": sha256(nc_path),
                    "archive_member": members[0],
                    "validation": "PASSED",
                }
                coords = {}
                for name in ("latitude", "longitude"):
                    coords[name] = {
                        "min": float(ds[name].min()),
                        "max": float(ds[name].max()),
                        "count": int(ds[name].size),
                    }
                manifest["coordinates"] = coords
                ds.close()
                (folder / "manifest.json").write_text(
                    json.dumps(manifest, indent=2), encoding="utf-8"
                )
                manifests.append(manifest)
                print(
                    f"REQUEST_OK: {month} | timestamps={len(ts)} | grid_values={values.size} | missing={len(missing)} | bytes={zip_path.stat().st_size + nc_path.stat().st_size}",
                    flush=True,
                )
            except Exception as e:
                print(
                    f"REQUEST_FAILED: {month} | {type(e).__name__}: {str(e)[:180]}",
                    flush=True,
                )
                return 20
        overall = {
            "status": "RESEARCH_STAGING_ONLY_NOT_BRONZE_NOT_GOLD_NOT_PRODUCTION",
            "provider": "Copernicus Atmosphere Data Store",
            "dataset": DATASET,
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "sample_design": "complete continuous calendar year 2025",
            "months": manifests,
            "total_native_timestamps": sum(x["timestamp_count"] for x in manifests),
            "total_grid_time_values": sum(x["grid_time_values"] for x in manifests),
            "total_zip_and_netcdf_bytes": sum(
                x["zip_bytes"] + x["netcdf_bytes"] for x in manifests
            ),
            "cdsapi_version": version("cdsapi"),
            "limitations": [
                "Full calendar year 2025 is continuous source coverage, but remains reanalysis rather than observations or operational forecast.",
                "EAC4 is reanalysis, not ground-monitor observations or an operational forecast.",
                "PM10 is extracted as a separate variable in a separate research cohort.",
                "No production publication or model training performed.",
            ],
        }
        (OUT / "manifest.json").write_text(
            json.dumps(overall, indent=2), encoding="utf-8"
        )
        print("MULTISEASON_DOWNLOAD_SUCCESS")
        print("MONTHS:", ",".join(MONTHS))
        print("TOTAL_TIMESTAMPS:", overall["total_native_timestamps"])
        print("TOTAL_GRID_VALUES:", overall["total_grid_time_values"])
        print("TOTAL_BYTES:", overall["total_zip_and_netcdf_bytes"])
        print("OUTPUT:", str(OUT))
        return 0
    finally:
        try:
            del client
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
