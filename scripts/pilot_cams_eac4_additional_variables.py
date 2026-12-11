from __future__ import annotations
import base64
import json
import os
import pathlib
import subprocess
import zipfile
import cdsapi
import xarray as xr

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = (
    ROOT
    / "data"
    / "staging"
    / "research"
    / "cams_eac4_additional_variables_pilot_20250115"
)
AREA = [32.2, 24.0, 21.5, 37.0]
TIMES = ["00:00", "03:00", "06:00", "09:00", "12:00", "15:00", "18:00", "21:00"]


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


def inspect(client, name, request):
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=False)
    zpath = folder / "response.zip"
    ncpath = folder / "response.nc"
    print("REQUEST_START", name, flush=True)
    client.retrieve("cams-global-reanalysis-eac4", request).download(str(zpath))
    with zipfile.ZipFile(zpath) as z:
        if z.testzip() is not None:
            raise ValueError(name + ": corrupt ZIP")
        members = [n for n in z.namelist() if n.lower().endswith(".nc")]
        if len(members) != 1:
            raise ValueError(name + ": unexpected NetCDF member count")
        with z.open(members[0]) as src, open(ncpath, "wb") as dst:
            while True:
                b = src.read(1024 * 1024)
                if not b:
                    break
                dst.write(b)
    ds = xr.open_dataset(ncpath)
    print(
        "REQUEST_OK",
        name,
        "dims",
        dict(ds.sizes),
        "vars",
        list(ds.data_vars),
        flush=True,
    )
    for v in ds.data_vars:
        da = ds[v]
        print(
            "VARIABLE",
            name,
            v,
            "units=",
            da.attrs.get("units"),
            "dims=",
            da.dims,
            "finite=",
            int(da.count().item()),
            flush=True,
        )
    print("TIMES", name, [str(x) for x in ds.valid_time.values], flush=True)
    ds.close()


def main():
    OUT.mkdir(parents=True, exist_ok=False)
    client = get_client()
    print("ADS_AUTHENTICATION_SUCCESS", flush=True)
    common = {
        "date": ["2025-01-15/2025-01-15"],
        "time": TIMES,
        "area": AREA,
        "data_format": "netcdf_zip",
    }
    single = {
        **common,
        "variable": [
            "particulate_matter_1um",
            "2m_temperature",
            "2m_dewpoint_temperature",
            "10m_u_component_of_wind",
            "10m_v_component_of_wind",
            "mean_sea_level_pressure",
            "dust_aerosol_optical_depth_550nm",
            "total_aerosol_optical_depth_550nm",
        ],
    }
    inspect(client, "single_level_pm1_weather_aod", single)
    gases = {
        **common,
        "variable": [
            "carbon_monoxide",
            "nitrogen_dioxide",
            "nitrogen_monoxide",
            "ozone",
            "sulphur_dioxide",
        ],
        "model_level": ["60"],
    }
    inspect(client, "surface_model_level_trace_gases", gases)
    (OUT / "PILOT_SUCCESS.txt").write_text(
        "Both additional-variable requests passed metadata and NetCDF inspection. Research only.",
        encoding="utf-8",
    )
    print("ADDITIONAL_VARIABLES_PILOT_SUCCESS", flush=True)


if __name__ == "__main__":
    main()
