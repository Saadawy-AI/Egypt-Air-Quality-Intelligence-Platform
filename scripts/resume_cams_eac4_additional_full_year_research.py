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


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def month_ranges(year):
    return [
        (
            f"{year}-{m:02d}",
            f"{year}-{m:02d}-01",
            str(
                (
                    pd.Timestamp(year=year, month=m, day=1) + pd.offsets.MonthEnd(0)
                ).date()
            ),
        )
        for m in range(1, 13)
    ]


def get_client():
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
    try:
        value = json.loads(p.stdout).get("value")
        if not value:
            raise RuntimeError("ADS credential response invalid")
        token = base64.b64decode(value).decode("utf-8")
    finally:
        p.stdout = ""
        p.stderr = ""
    client = cdsapi.Client(
        url="https://ads.atmosphere.copernicus.eu/api", key=token, quiet=True
    )
    del token
    return client


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("single", "gases"):
        print("Usage: script.py YEAR single|gases")
        return 2
    year = int(sys.argv[1])
    if year not in (2024, 2025):
        print("Only approved years 2024/2025")
        return 2
    group = sys.argv[2]
    variables = SINGLE if group == "single" else GASES
    suffix = (
        "additional_single_level"
        if group == "single"
        else "additional_trace_gases_level60"
    )
    out = ROOT / "data" / "staging" / "research" / f"cams_eac4_{suffix}_{year}"
    out.mkdir(parents=True, exist_ok=True)
    client = get_client()
    print("ADS_AUTHENTICATION_SUCCESS", "YEAR", year, "GROUP", group, flush=True)
    manifests = []
    try:
        for month, start, end in month_ranges(year):
            folder = out / month
            folder.mkdir(exist_ok=True)
            mp = folder / "manifest.json"
            if mp.exists():
                try:
                    prior = json.loads(mp.read_text(encoding="utf-8"))
                    if prior.get("validation") == "PASSED":
                        manifests.append(prior)
                        print("SKIP_VALIDATED_MONTH", month, flush=True)
                        continue
                except Exception:
                    pass
            zp = folder / f"cams_eac4_{group}_{month}.zip"
            nc = folder / f"cams_eac4_{group}_{month}.nc"
            for stale in (zp, nc):
                if stale.exists():
                    stale.replace(stale.with_suffix(stale.suffix + ".incomplete"))
            req = {
                "variable": list(variables),
                "date": [f"{start}/{end}"],
                "time": TIMES,
                "area": AREA,
                "data_format": "netcdf_zip",
            }
            if group == "gases":
                req["model_level"] = ["60"]
            print("REQUEST_START", month, group, flush=True)
            try:
                client.retrieve(DATASET, req).download(str(zp))
                with zipfile.ZipFile(zp) as z:
                    if z.testzip() is not None:
                        raise ValueError("ZIP integrity failure")
                    members = [n for n in z.namelist() if n.lower().endswith(".nc")]
                    if len(members) != 1:
                        raise ValueError(
                            f"Expected one NetCDF member, got {len(members)}"
                        )
                    with z.open(members[0]) as src, open(nc, "wb") as dst:
                        while True:
                            b = src.read(1024 * 1024)
                            if not b:
                                break
                            dst.write(b)
                ds = xr.open_dataset(nc)
                ts = pd.DatetimeIndex(pd.to_datetime(ds.valid_time.values))
                expected = pd.date_range(start, end, freq="D")
                expected = pd.DatetimeIndex(
                    [
                        d + pd.Timedelta(hours=h)
                        for d in expected
                        for h in range(0, 24, 3)
                    ]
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
                if group == "gases":
                    if "model_level" not in ds.coords or list(
                        np.asarray(ds.model_level.values).reshape(-1)
                    ) != [60]:
                        raise ValueError(
                            f"Expected only model_level 60; got {ds.get('model_level')}"
                        )
                var_stats = {}
                for requested, actual in variables.items():
                    if actual not in ds.data_vars:
                        raise ValueError(f"Missing variable {actual}")
                    da = ds[actual]
                    arr = np.asarray(da.values)
                    valid = arr[np.isfinite(arr)]
                    if not valid.size or valid.size != arr.size:
                        raise ValueError(
                            f"{actual} has non-finite grid values {arr.size - valid.size}/{arr.size}"
                        )
                    var_stats[actual] = {
                        "requested_name": requested,
                        "units": da.attrs.get("units"),
                        "dimensions": list(da.dims),
                        "shape": list(arr.shape),
                        "finite_values": int(valid.size),
                        "min": float(valid.min()),
                        "mean": float(valid.mean()),
                        "max": float(valid.max()),
                    }
                coords = {
                    n: {
                        "min": float(ds[n].min()),
                        "max": float(ds[n].max()),
                        "count": int(ds[n].size),
                    }
                    for n in ("latitude", "longitude")
                }
                manifest = {
                    "month": month,
                    "year": year,
                    "group": group,
                    "dataset": DATASET,
                    "model_level": 60 if group == "gases" else None,
                    "variables": var_stats,
                    "date_start_utc": start,
                    "date_end_utc": end,
                    "native_cadence": "3-hourly",
                    "timestamp_count": len(ts),
                    "expected_timestamp_count": len(expected),
                    "missing_timestamps": 0,
                    "duplicate_timestamps": False,
                    "dimensions": {k: int(v) for k, v in ds.sizes.items()},
                    "coordinates": coords,
                    "area_n_w_s_e": AREA,
                    "resolution_degrees": 0.75,
                    "zip_bytes": zp.stat().st_size,
                    "netcdf_bytes": nc.stat().st_size,
                    "zip_sha256": sha256(zp),
                    "netcdf_sha256": sha256(nc),
                    "archive_member": members[0],
                    "validation": "PASSED",
                }
                ds.close()
                (folder / "manifest.json").write_text(
                    json.dumps(manifest, indent=2), encoding="utf-8"
                )
                manifests.append(manifest)
                print(
                    "REQUEST_OK",
                    month,
                    "timestamps",
                    len(ts),
                    "vars",
                    ",".join(var_stats),
                    "bytes",
                    zp.stat().st_size + nc.stat().st_size,
                    flush=True,
                )
            except Exception as e:
                print(
                    "REQUEST_FAILED", month, type(e).__name__, str(e)[:300], flush=True
                )
                return 20
        overall = {
            "status": "RESEARCH_STAGING_ONLY_NOT_BRONZE_NOT_GOLD_NOT_PRODUCTION",
            "provider": "Copernicus Atmosphere Data Store",
            "dataset": DATASET,
            "year": year,
            "group": group,
            "model_level": 60 if group == "gases" else None,
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "months": manifests,
            "total_native_timestamps": sum(x["timestamp_count"] for x in manifests),
            "total_bytes": sum(x["zip_bytes"] + x["netcdf_bytes"] for x in manifests),
            "cdsapi_version": version("cdsapi"),
            "limitations": [
                "EAC4 is modeled reanalysis, not ground-monitor observations or operational forecasts.",
                "Gas fields are model-level-60 mass mixing ratios (kg/kg), not direct surface concentrations.",
                "Weather and aerosol optical-depth variables are covariates, not particulate mass targets.",
                "No model training, Gold publication, production write, or scheduling performed.",
            ],
        }
        (out / "manifest.json").write_text(
            json.dumps(overall, indent=2), encoding="utf-8"
        )
        print(
            "FULL_YEAR_ADDITIONAL_VARIABLES_SUCCESS",
            year,
            group,
            "timestamps",
            overall["total_native_timestamps"],
            "output",
            str(out),
            flush=True,
        )
        return 0
    finally:
        del client


if __name__ == "__main__":
    sys.exit(main())
