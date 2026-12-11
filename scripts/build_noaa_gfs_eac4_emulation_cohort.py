"""Build the NOAA GFS -> CAMS EAC4 research-emulation cohort.

Downloads only Egypt-area NCSS NetCDF subsets from the official GDEX historical
GFS archive. Targets remain CAMS EAC4 modeled-reanalysis period means. This is
not independent ground-truth validation or an operational forecast release.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time as time_module
from threading import Lock
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests
import xarray as xr

from ml.evaluation.noaa_gfs_forecast_vintage import (
    ForecastSlot,
    build_forecast_week,
    weekly_target_starts,
)
from ml.evaluation.noaa_gfs_spatial import (
    aggregate_grid_field,
    build_governorate_grid_weights,
)

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
TARGETS_PATH = (
    ROOT / "data/staging/research/cams_eac4_reanalysis_supervised_v2/"
    "training_label_candidates.parquet"
)
TARGET_MANIFEST_PATH = (
    ROOT / "data/staging/research/cams_eac4_reanalysis_supervised_v2/manifest.json"
)
GOVERNORATE_GEOJSON = (
    ROOT / "data/reference/geography/processed/"
    "capmas_governorates_2017_validated.geojson"
)
OUTPUT_ROOT = ROOT / "data/staging/research/noaa_gfs_eac4_emulation_v1"
NCSS_ROOT = "https://thredds.rda.ucar.edu/thredds/ncss/grid/files/g/d084001"
NCSS_BBOX = {
    "north": "31.8",
    "south": "21.5",
    "west": "24.5",
    "east": "37.5",
}
FIELD_GROUPS = {
    "t2m": {
        "var": "Temperature_height_above_ground",
        "vertCoord": "2",
        "expected_variables": ["Temperature_height_above_ground"],
        "expected_height": 2.0,
    },
    "wind10m": {
        "var": (
            "u-component_of_wind_height_above_ground,"
            "v-component_of_wind_height_above_ground"
        ),
        "vertCoord": "10",
        "expected_variables": [
            "u-component_of_wind_height_above_ground",
            "v-component_of_wind_height_above_ground",
        ],
        "expected_height": 10.0,
    },
}
GOVERNORATE_CODES = (
    "01",
    "02",
    "03",
    "04",
    "11",
    "12",
    "13",
    "14",
    "15",
    "16",
    "17",
    "18",
    "19",
    "21",
    "22",
    "23",
    "24",
    "25",
    "26",
    "27",
    "28",
    "29",
    "31",
    "32",
    "33",
    "34",
    "35",
)
FEATURE_COLUMNS = (
    [
        "gfs_t2m_c",
        "gfs_u10_ms",
        "gfs_v10_ms",
        "gfs_wind_speed_10m_ms",
        "forecast_lead_hours",
        "forecast_lead_day",
        "day_of_year_sin",
        "day_of_year_cos",
    ]
    + [f"period_{period}" for period in ("morning", "midday", "evening_night")]
    + [f"governorate_{code}" for code in GOVERNORATE_CODES]
)
PERIODS = ("morning", "midday", "evening_night")
NETCDF_READ_LOCK = Lock()
GOVERNORATE_CODES = (
    "01",
    "02",
    "03",
    "04",
    "11",
    "12",
    "13",
    "14",
    "15",
    "16",
    "17",
    "18",
    "19",
    "21",
    "22",
    "23",
    "24",
    "25",
    "26",
    "27",
    "28",
    "29",
    "31",
    "32",
    "33",
    "34",
    "35",
)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_iso_utc(value: Any) -> str:
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize("UTC")
    else:
        stamp = stamp.tz_convert("UTC")
    return stamp.isoformat().replace("+00:00", "Z")


def _dataset_path(slot: ForecastSlot) -> tuple[str, str]:
    origin = pd.Timestamp(slot.forecast_origin_utc).to_pydatetime()
    run_date = origin.date()
    lead = slot.forecast_lead_hours
    run_stamp = origin.strftime("%Y%m%d%H")
    date_text = origin.strftime("%Y%m%d")
    filename = f"gfs.0p25.{run_stamp}.f{lead:03d}.grib2"
    relative = f"{run_date.year}/{date_text}/{filename}"
    return f"{NCSS_ROOT}/{relative}", relative


def _validate_netcdf_file(path: Path, slot: ForecastSlot, group_name: str) -> dict:
    # netCDF4/HDF5 library access is serialized because the Windows build is not
    # safe to open/close the same backend concurrently from worker threads.
    with NETCDF_READ_LOCK:
        return _validate_netcdf_file_unlocked(path, slot, group_name)


def _validate_netcdf_file_unlocked(
    path: Path, slot: ForecastSlot, group_name: str
) -> dict:
    spec = FIELD_GROUPS[group_name]
    with xr.open_dataset(path) as dataset:
        missing = set(spec["expected_variables"]) - set(dataset.data_vars)
        if missing:
            raise ValueError(f"{path} is missing variables: {sorted(missing)}")
        valid_time_coordinates = [
            name
            for name in dataset.coords
            if name.lower().startswith("time") and name.lower() != "reftime"
        ]
        if "reftime" not in dataset.coords or not valid_time_coordinates:
            raise ValueError(f"{path} is missing forecast reference/valid time")
        reference_time = safe_iso_utc(dataset["reftime"].values)
        valid_time_coordinate = valid_time_coordinates[0]
        valid_values = [
            safe_iso_utc(value)
            for value in np.atleast_1d(dataset[valid_time_coordinate].values)
        ]
        if reference_time != slot.forecast_origin_utc:
            raise ValueError(
                f"Run mismatch in {path}: {reference_time} != {slot.forecast_origin_utc}"
            )
        if slot.forecast_valid_time_utc not in valid_values:
            raise ValueError(
                f"Valid-time mismatch in {path}: {valid_values} does not contain "
                f"{slot.forecast_valid_time_utc}"
            )
        height_coordinates = [
            name for name in dataset.coords if "height_above_ground" in name.lower()
        ]
        matched_height = False
        for coordinate in height_coordinates:
            values = np.asarray(dataset[coordinate].values, dtype=float).reshape(-1)
            if np.any(np.isclose(values, spec["expected_height"], atol=1e-6)):
                matched_height = True
        if not matched_height:
            raise ValueError(
                f"{path} does not contain expected {spec['expected_height']}m level"
            )
        latitudes = dataset["latitude"].values.astype(float)
        longitudes = dataset["longitude"].values.astype(float)
        if len(latitudes) < 10 or len(longitudes) < 10:
            raise ValueError("NCSS response is not a useful Egypt grid subset")
        units = {
            name: dataset[name].attrs.get("units")
            for name in spec["expected_variables"]
        }
        model_generation = dataset.attrs.get(
            "Analysis_or_forecast_generating_process_identifier_defined_by_originating_centre"
        ) or dataset.attrs.get("Analysis_or_forecast_generating_process_identifier")
        originating_centre = dataset.attrs.get("Originating_or_generating_Center")
    return {
        "forecast_initialization_utc": reference_time,
        "forecast_valid_time_utc": slot.forecast_valid_time_utc,
        "forecast_lead_hours": slot.forecast_lead_hours,
        "latitude_count": int(len(latitudes)),
        "longitude_count": int(len(longitudes)),
        "latitude_min": float(np.min(latitudes)),
        "latitude_max": float(np.max(latitudes)),
        "longitude_min": float(np.min(longitudes)),
        "longitude_max": float(np.max(longitudes)),
        "variables": spec["expected_variables"],
        "units": units,
        "model_generation_description": model_generation,
        "originating_centre": originating_centre,
    }


def _download_one(slot: ForecastSlot, group_name: str, raw_root: Path) -> dict:
    spec = FIELD_GROUPS[group_name]
    base_url, dataset_id = _dataset_path(slot)
    folder = (
        raw_root
        / f"issue={slot.forecast_origin_utc.replace(':', '').replace('-', '')}"
        / f"lead={slot.forecast_lead_hours:03d}"
    )
    folder.mkdir(parents=True, exist_ok=True)
    netcdf_path = folder / f"{group_name}.nc"
    metadata_path = folder / f"{group_name}.json"

    if netcdf_path.is_file() and metadata_path.is_file():
        existing = json.loads(metadata_path.read_text(encoding="utf-8"))
        actual_hash = sha256_file(netcdf_path)
        if actual_hash != existing.get("subset_netcdf_sha256"):
            raise ValueError(f"Cached subset hash mismatch: {netcdf_path}")
        _validate_netcdf_file(netcdf_path, slot, group_name)
        existing["local_subset_path"] = str(netcdf_path.relative_to(ROOT))
        existing["local_subset_sha256"] = actual_hash
        metadata_path.write_text(
            json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return existing

    parameters = {
        **NCSS_BBOX,
        "var": spec["var"],
        "vertCoord": spec["vertCoord"],
        "time": slot.forecast_valid_time_utc,
        "accept": "netCDF",
    }
    response = None
    last_error = None
    for attempt in range(1, 6):
        try:
            response = requests.get(
                base_url,
                params=parameters,
                timeout=(12, 60),
                headers={"User-Agent": "EAQI-research/1.0 (NOAA-GFS-GDEX-NCSS)"},
            )
            if response.status_code == 200:
                break
            if response.status_code not in {408, 429, 500, 502, 503, 504}:
                raise RuntimeError(
                    f"NCSS HTTP {response.status_code} for {dataset_id}: "
                    f"{response.text[:600]}"
                )
            last_error = RuntimeError(
                f"NCSS HTTP {response.status_code} for {dataset_id}"
            )
        except requests.RequestException as exc:
            last_error = exc
        if attempt < 5:
            retry_after = 0.0
            if response is not None:
                try:
                    retry_after = float(response.headers.get("Retry-After", "0"))
                except ValueError:
                    retry_after = 0.0
            time_module.sleep(max(retry_after, min(2**attempt, 20)))

    if response is None or response.status_code != 200:
        raise RuntimeError(
            f"NCSS download failed after retries for {dataset_id}/{group_name}: "
            f"{last_error}"
        )
    if len(response.content) < 2048 or not (
        response.content.startswith(b"CDF") or response.content.startswith(b"\x89HDF")
    ):
        raise ValueError(
            f"NCSS returned an invalid/suspicious NetCDF body for "
            f"{dataset_id}/{group_name}: {response.headers.get('Content-Type')} "
            f"{response.text[:300]}"
        )

    temporary = netcdf_path.with_suffix(".nc.tmp")
    temporary.write_bytes(response.content)
    temporary.replace(netcdf_path)
    verified = _validate_netcdf_file(netcdf_path, slot, group_name)
    metadata = {
        "provider": "NOAA/NCEP via NSF NCAR GDEX",
        "dataset_id": "d084001",
        "dataset_doi": "10.5065/D65D8PWK",
        "source_file_id": dataset_id,
        "source_format": "WMO GRIB2",
        "access_method": "THREDDS NetCDF Subset Service",
        "subset_request_url": response.url,
        "subset_request_parameters": parameters,
        "subset_format": "NetCDF",
        "field_group": group_name,
        "forecast_run_id": (
            pd.Timestamp(slot.forecast_origin_utc).strftime("%Y%m%d%H")
        ),
        "forecast_initialization_utc": slot.forecast_origin_utc,
        "forecast_valid_time_utc": slot.forecast_valid_time_utc,
        "forecast_lead_hours": slot.forecast_lead_hours,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "http_date_header": response.headers.get("Date"),
        "http_last_modified_header": response.headers.get("Last-Modified"),
        "http_etag": response.headers.get("ETag"),
        "http_status": int(response.status_code),
        "content_type": response.headers.get("Content-Type"),
        "local_subset_path": str(netcdf_path.relative_to(ROOT)),
        "subset_netcdf_bytes": int(len(response.content)),
        "subset_netcdf_sha256": sha256_bytes(response.content),
        "local_subset_sha256": sha256_bytes(response.content),
        "original_grib_sha256": None,
        "provider_available_at_utc": None,
        "availability_verified": False,
        "provider_available_time_note": (
            "TDS retrieval time and HTTP metadata are not treated as original "
            "GFS publication/availability time."
        ),
        **verified,
    }
    metadata_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return metadata


def _load_field(path: Path, variable: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with xr.open_dataset(path) as dataset:
        field = dataset[variable].squeeze(drop=True).transpose("latitude", "longitude")
        values = field.values.astype(float)
        latitudes = dataset["latitude"].values.astype(float)
        longitudes = dataset["longitude"].values.astype(float)
    return values, latitudes, longitudes


def _feature_rows_for_slot(
    slot: ForecastSlot,
    raw_root: Path,
    weights: pd.DataFrame,
) -> list[dict]:
    issue_folder = (
        raw_root
        / f"issue={slot.forecast_origin_utc.replace(':', '').replace('-', '')}"
        / f"lead={slot.forecast_lead_hours:03d}"
    )
    t2m_metadata = json.loads((issue_folder / "t2m.json").read_text(encoding="utf-8"))
    wind_metadata = json.loads(
        (issue_folder / "wind10m.json").read_text(encoding="utf-8")
    )
    if (
        t2m_metadata.get("forecast_initialization_utc") != slot.forecast_origin_utc
        or wind_metadata.get("forecast_initialization_utc") != slot.forecast_origin_utc
        or t2m_metadata.get("forecast_lead_hours") != slot.forecast_lead_hours
        or wind_metadata.get("forecast_lead_hours") != slot.forecast_lead_hours
    ):
        raise ValueError(
            "GFS raw subset sidecar lineage does not match its feature slot"
        )
    if t2m_metadata.get("model_generation_description") != wind_metadata.get(
        "model_generation_description"
    ):
        raise ValueError(
            "GFS field groups report different model generations for one run"
        )
    t2m, lat, lon = _load_field(
        issue_folder / "t2m.nc", "Temperature_height_above_ground"
    )
    u10, wind_lat, wind_lon = _load_field(
        issue_folder / "wind10m.nc", "u-component_of_wind_height_above_ground"
    )
    v10, _, _ = _load_field(
        issue_folder / "wind10m.nc", "v-component_of_wind_height_above_ground"
    )
    if not (np.array_equal(lat, wind_lat) and np.array_equal(lon, wind_lon)):
        raise ValueError("GFS temperature and wind subset grids do not match")

    temp_gov = aggregate_grid_field(t2m, lat, lon, weights)
    u_gov = aggregate_grid_field(u10, lat, lon, weights)
    v_gov = aggregate_grid_field(v10, lat, lon, weights)
    fields = (
        temp_gov.rename(columns={"value": "gfs_t2m_k"})
        .merge(
            u_gov[["governorate_code", "value"]].rename(
                columns={"value": "gfs_u10_ms"}
            ),
            on="governorate_code",
            validate="one_to_one",
        )
        .merge(
            v_gov[["governorate_code", "value"]].rename(
                columns={"value": "gfs_v10_ms"}
            ),
            on="governorate_code",
            validate="one_to_one",
        )
    )
    fields["gfs_t2m_c"] = fields["gfs_t2m_k"] - 273.15
    fields["gfs_wind_speed_10m_ms"] = np.hypot(
        fields["gfs_u10_ms"], fields["gfs_v10_ms"]
    )
    valid_time = pd.Timestamp(slot.forecast_valid_time_utc)
    day_of_year = valid_time.dayofyear
    fields["day_of_year_sin"] = math.sin(2 * math.pi * day_of_year / 365.2425)
    fields["day_of_year_cos"] = math.cos(2 * math.pi * day_of_year / 365.2425)
    fields["forecast_lead_hours"] = slot.forecast_lead_hours
    fields["forecast_lead_day"] = int(math.ceil(slot.forecast_lead_hours / 24))
    fields["forecast_origin_utc"] = slot.forecast_origin_utc
    fields["forecast_initialization_utc"] = slot.forecast_origin_utc
    fields["forecast_valid_time_utc"] = slot.forecast_valid_time_utc
    fields["forecast_availability_time_utc"] = pd.NaT
    fields["availability_verified"] = False
    fields["forecast_run_id"] = pd.Timestamp(slot.forecast_origin_utc).strftime(
        "%Y%m%d%H"
    )
    fields["gfs_t2m_subset_sha256"] = t2m_metadata["subset_netcdf_sha256"]
    fields["gfs_wind10m_subset_sha256"] = wind_metadata["subset_netcdf_sha256"]
    fields["gfs_t2m_retrieved_at_utc"] = t2m_metadata["retrieved_at_utc"]
    fields["gfs_wind10m_retrieved_at_utc"] = wind_metadata["retrieved_at_utc"]
    fields["gfs_t2m_source_file_id"] = t2m_metadata["source_file_id"]
    fields["gfs_wind10m_source_file_id"] = wind_metadata["source_file_id"]
    fields["gfs_model_generation_description"] = t2m_metadata.get(
        "model_generation_description"
    )
    fields["target_date"] = slot.target_date
    fields["period"] = slot.period
    fields["interval_start_utc"] = slot.interval_start_utc
    fields["interval_end_utc"] = slot.interval_end_utc
    for period in PERIODS:
        fields[f"period_{period}"] = int(slot.period == period)
    for code in GOVERNORATE_CODES:
        fields[f"governorate_{code}"] = (fields["governorate_code"] == code).astype(
            "int8"
        )
    return fields.to_dict(orient="records")


def build_cohort(
    target_start_dates: list[date],
    output_root: Path,
    *,
    workers: int = 2,
) -> dict:
    raw_root = output_root / "raw_ncss"
    raw_root.mkdir(parents=True, exist_ok=True)
    all_slots = []
    selected_issue_hours = {}
    for target_start in target_start_dates:
        selected_slots = None
        last_missing_cycle = None
        # The 2024-09-16 target week has two confirmed 00Z archive holes
        # (f039 and f135). A complete 18Z previous-day cycle was independently
        # checked across all 21 t2m and 21 wind10m subsets, so use it for this
        # week only; all other weeks retain the preferred 00Z cycle.
        issue_hours_to_try = (18, 0) if target_start == date(2024, 9, 16) else (0,)
        for issue_hour in issue_hours_to_try:
            candidate_slots = build_forecast_week(
                target_start, issue_hour_utc=issue_hour
            )
            try:
                # Download/cache the first temperature subset as a cycle-availability
                # probe. The same bytes are reused by the full feature build below.
                _download_one(candidate_slots[0], "t2m", raw_root)
                selected_slots = candidate_slots
                break
            except RuntimeError as exc:
                if "NCSS HTTP 404" not in str(exc) and "FileNotFound" not in str(exc):
                    raise
                last_missing_cycle = exc
        if selected_slots is None:
            raise RuntimeError(
                f"No usable configured GFS archive cycle for target week "
                f"{target_start}: {last_missing_cycle}"
            )
        issue_hour = pd.Timestamp(selected_slots[0].forecast_origin_utc).hour
        selected_issue_hours[target_start.isoformat()] = issue_hour
        all_slots.extend(selected_slots)
        print(
            f"Selected GFS {issue_hour:02d}Z for target week {target_start.isoformat()}"
        )
    jobs = [(slot, group_name) for slot in all_slots for group_name in FIELD_GROUPS]
    downloaded = []
    print(
        f"Planned {len(target_start_dates)} weekly issue cycles, "
        f"{len(all_slots)} target-period slots, {len(jobs)} NCSS subsets."
    )
    with ThreadPoolExecutor(max_workers=max(1, min(workers, 4))) as executor:
        futures = {
            executor.submit(_download_one, slot, group_name, raw_root): (
                slot.forecast_origin_utc,
                slot.forecast_lead_hours,
                group_name,
            )
            for slot, group_name in jobs
        }
        completed = 0
        for future in as_completed(futures):
            downloaded.append(future.result())
            completed += 1
            if completed % 20 == 0 or completed == len(futures):
                print(f"NCSS subsets completed: {completed}/{len(futures)}")

    first_slot = all_slots[0]
    first_t2m = (
        raw_root
        / f"issue={first_slot.forecast_origin_utc.replace(':', '').replace('-', '')}"
        / f"lead={first_slot.forecast_lead_hours:03d}"
        / "t2m.nc"
    )
    _, latitudes, longitudes = _load_field(first_t2m, "Temperature_height_above_ground")
    weights = build_governorate_grid_weights(latitudes, longitudes, GOVERNORATE_GEOJSON)
    output_root.mkdir(parents=True, exist_ok=True)
    weights_path = output_root / "gfs_025_governorate_grid_weights.parquet"
    weights.to_parquet(weights_path, index=False)
    weights_csv = output_root / "gfs_025_governorate_grid_weights.csv"
    weights.to_csv(weights_csv, index=False)

    feature_rows = []
    for index, slot in enumerate(all_slots, start=1):
        feature_rows.extend(_feature_rows_for_slot(slot, raw_root, weights))
        if index % 20 == 0 or index == len(all_slots):
            print(f"Governorate feature slots aggregated: {index}/{len(all_slots)}")
    features = pd.DataFrame(feature_rows)
    if features.duplicated(
        ["forecast_origin_utc", "target_date", "period", "governorate_code"]
    ).any():
        raise ValueError("Duplicate GFS governorate-period feature grain")
    if features["governorate_code"].nunique() != 27:
        raise ValueError("GFS feature dataset does not contain all 27 governorates")

    if not TARGETS_PATH.is_file() or not TARGET_MANIFEST_PATH.is_file():
        raise FileNotFoundError("Qualified EAC4 target-candidate dataset is missing")
    targets = pd.read_parquet(TARGETS_PATH)
    targets = targets[targets["training_label_eligible"].astype(bool)].copy()
    targets = targets.rename(columns={"quality_status": "target_quality_status"})
    targets["governorate_code"] = targets["governorate_code"].astype(str).str.zfill(2)
    targets["period_start_date"] = pd.to_datetime(
        targets["period_start_date"], errors="raise"
    ).dt.strftime("%Y-%m-%d")
    targets["period"] = targets["period"].astype(str).str.lower()
    features = features.rename(columns={"target_date": "period_start_date"})
    joined = features.merge(
        targets,
        on=["governorate_code", "period_start_date", "period"],
        how="inner",
        validate="one_to_many",
        suffixes=("", "_target"),
    )
    if joined.empty:
        raise ValueError("No GFS forecast feature rows matched EAC4 target labels")
    if joined["pollutant"].nunique() != 2:
        raise ValueError("Both PM2.5 and PM10 targets must be present")
    if joined["governorate_code"].nunique() != 27:
        raise ValueError("Joined research cohort does not span 27 governorates")
    if not np.isfinite(joined[FEATURE_COLUMNS].to_numpy(dtype=float)).all():
        raise ValueError("Joined research cohort contains non-finite model features")

    origins = sorted(joined["forecast_origin_utc"].unique())
    if len(origins) >= 20:
        train_end = max(1, int(len(origins) * 0.70))
        validation_end = max(train_end + 1, int(len(origins) * 0.85))
        train_origins = set(origins[:train_end])
        validation_origins = set(origins[train_end:validation_end])
        joined["dataset_split"] = np.select(
            [
                joined["forecast_origin_utc"].isin(train_origins),
                joined["forecast_origin_utc"].isin(validation_origins),
            ],
            ["train", "validation"],
            default="test",
        )
    else:
        joined["dataset_split"] = "pilot_unpartitioned"

    joined["target_semantics"] = "modeled_reanalysis_value"
    joined["target_source_cohort"] = "cams_eac4_reanalysis"
    joined["feature_source_cohort"] = "noaa_gfs_025_forecast"
    joined["data_snapshot_semantics"] = (
        "archived_gfs_forecast_to_cams_eac4_reanalysis_emulation"
    )
    joined["point_in_time_eligible"] = False
    joined["operational_forecast_eligible"] = False
    joined["feature_set_version"] = "noaa_gfs_025_period_anchor_weather_v1"
    joined["quality_status"] = "research_emulation_only"
    joined = joined.sort_values(
        [
            "forecast_origin_utc",
            "forecast_valid_time_utc",
            "governorate_code",
            "pollutant",
        ]
    ).reset_index(drop=True)

    feature_path = output_root / "governorate_period_features.parquet"
    cohort_path = output_root / "training_cohort_candidate.parquet"
    cohort_csv_path = output_root / "training_cohort_candidate.csv"
    feature_csv_path = output_root / "governorate_period_features.csv"
    features.to_parquet(feature_path, index=False)
    joined.to_parquet(cohort_path, index=False)
    joined.to_csv(cohort_csv_path, index=False)
    features.to_csv(feature_csv_path, index=False)

    file_inventory = []
    for item in downloaded:
        file_inventory.append(item)
    file_inventory.sort(
        key=lambda item: (
            item["forecast_initialization_utc"],
            item["forecast_lead_hours"],
            item["field_group"],
        )
    )
    files_manifest = output_root / "ncss_subset_manifest.json"
    files_manifest.write_text(
        json.dumps(file_inventory, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    target_manifest = json.loads(TARGET_MANIFEST_PATH.read_text(encoding="utf-8"))
    target_hash = sha256_file(TARGETS_PATH)
    target_manifest_hash = sha256_file(TARGET_MANIFEST_PATH)
    weights_hash = sha256_file(weights_path)
    artifact_inputs = [item["subset_netcdf_sha256"] for item in file_inventory]
    identity = {
        "target_manifest_sha256": target_manifest_hash,
        "target_labels_sha256": target_hash,
        "spatial_weights_sha256": weights_hash,
        "ncss_subset_sha256": sorted(artifact_inputs),
        "feature_columns": FEATURE_COLUMNS,
        "feature_set_version": "noaa_gfs_025_period_anchor_weather_v1",
        "issue_cycles": origins,
    }
    snapshot_id = sha256_bytes(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    )

    def output_record(path: Path, rows: int) -> dict:
        return {
            "path": str(path.relative_to(ROOT)),
            "sha256": sha256_file(path),
            "rows": int(rows),
            "bytes": int(path.stat().st_size),
        }

    row_summary = {
        "rows": int(len(joined)),
        "governorates": int(joined["governorate_code"].nunique()),
        "issue_cycles": int(joined["forecast_origin_utc"].nunique()),
        "target_periods": int(
            joined[["period_start_date", "period"]].drop_duplicates().shape[0]
        ),
        "rows_by_pollutant": {
            str(key): int(value)
            for key, value in joined.groupby("pollutant").size().items()
        },
        "rows_by_period": {
            str(key): int(value)
            for key, value in joined.groupby("period").size().items()
        },
        "rows_by_split": {
            str(key): int(value)
            for key, value in joined.groupby("dataset_split").size().items()
        },
        "forecast_lead_hours_min": int(joined["forecast_lead_hours"].min()),
        "forecast_lead_hours_max": int(joined["forecast_lead_hours"].max()),
        "feature_count": len(FEATURE_COLUMNS),
        "all_features_finite": bool(
            np.isfinite(joined[FEATURE_COLUMNS].to_numpy(dtype=float)).all()
        ),
        "spatial_coverage_min": float(
            weights.groupby("governorate_code")["spatial_coverage_ratio"].first().min()
        ),
        "spatial_coverage_max": float(
            weights.groupby("governorate_code")["spatial_coverage_ratio"].first().max()
        ),
    }
    full_schedule = (
        len(target_start_dates) >= 100
        and target_start_dates[0] <= date(2024, 1, 1)
        and target_start_dates[-1] >= date(2025, 12, 22)
    )
    cohort_manifest = {
        "dataset_name": "NOAA_GFS_to_CAMS_EAC4_seven_day_emulation_v1",
        "status": (
            "RESEARCH_COHORT_PENDING_OWNER_APPROVAL"
            if full_schedule
            else "PILOT_ONLY_NOT_TRAINING_READY"
        ),
        "training_approved": False,
        "quality_gates_passed": True,
        "release_decision": (
            "READY_FOR_OWNER_APPROVAL_REVIEW"
            if full_schedule
            else "BLOCKED_INCOMPLETE_HISTORICAL_FORECAST_COHORT"
        ),
        "data_snapshot_id": snapshot_id,
        "source_cohort": "noaa_gfs_025_forecast_to_cams_eac4_emulation",
        "source_cohorts": [
            "noaa_gfs_025_forecast",
            "cams_eac4_reanalysis",
        ],
        "target_semantics": "modeled_reanalysis_value",
        "target_source_cohort": "cams_eac4_reanalysis",
        "feature_source_cohort": "noaa_gfs_025_forecast",
        "feature_set_version": "noaa_gfs_025_period_anchor_weather_v1",
        "feature_columns": FEATURE_COLUMNS,
        "governorate_codes": list(GOVERNORATE_CODES),
        "point_in_time_features_verified": False,
        "operational_forecast_eligible": False,
        "forecast_vintage_status": "archived_forecast_emulation_not_pit_qualified",
        "availability_time_utc_verified": False,
        "forecast_initialization_verified": True,
        "forecast_lead_verified": True,
        "availability_semantics": (
            "Historical GFS forecast initialization and lead are verified from "
            "NCSS dataset coordinates; original provider publication/availability "
            "time at issue is not verified."
        ),
        "spatial_scope": "CAPMAS_admin1_27_governorates_area_weighted_GFS_025",
        "temporal_scope": {
            "target_start_dates": [item.isoformat() for item in target_start_dates],
            "first_forecast_origin_utc": origins[0],
            "last_forecast_origin_utc": origins[-1],
            "target_window_days_per_origin": 7,
            "forecast_slots_per_origin": 21,
            "selected_forecast_cycle_utc": "mixed_by_target_start",
            "selected_issue_hour_counts": {
                str(key): int(value)
                for key, value in pd.Series(list(selected_issue_hours.values()))
                .value_counts()
                .sort_index()
                .items()
            },
            "selected_issue_hours_by_target_start": selected_issue_hours,
            "maximum_forecast_lead_hours": int(joined["forecast_lead_hours"].max()),
        },
        "target_periods": {
            "timezone": "Africa/Cairo",
            "periods": {
                "morning": "06:00-12:00 local",
                "midday": "12:00-18:00 local",
                "evening_night": "18:00-06:00 next local date",
            },
            "feature_anchor": (
                "First 3-hourly GFS valid time at or after each local period start; "
                "the target remains the full CAMS EAC4 period mean."
            ),
        },
        "target_definition": {
            "pollutants": ["PM25", "PM10"],
            "unit": "ug/m3",
            "label_source": "CAMS EAC4 2024-2025 complete period labels",
            "label_semantics": "modeled reanalysis, not ground observation",
        },
        "row_summary": row_summary,
        "target_input": {
            "manifest_path": str(TARGET_MANIFEST_PATH.relative_to(ROOT)),
            "manifest_sha256": target_manifest_hash,
            "training_label_candidates_path": str(TARGETS_PATH.relative_to(ROOT)),
            "training_label_candidates_sha256": target_hash,
            "source_snapshot_id": target_manifest.get("data_snapshot_id"),
        },
        "ncss_source": {
            "provider": "NOAA/NCEP via NSF NCAR GDEX",
            "dataset_id": "d084001",
            "doi": "10.5065/D65D8PWK",
            "format": "WMO GRIB2, subset to NetCDF",
            "source_grid_degrees": 0.25,
            "forecast_cycle": "00 UTC daily; 18 UTC previous day for target week 2024-09-16",
            "supported_issue_hours_utc": [0, 18],
            "forecast_file_step_hours": 3,
            "variables": {
                "gfs_t2m_c": {
                    "source_variable": "Temperature_height_above_ground",
                    "height_m": 2,
                    "source_unit": "K",
                    "stored_unit": "degC",
                    "transform": "K - 273.15",
                },
                "gfs_u10_ms": {
                    "source_variable": "u-component_of_wind_height_above_ground",
                    "height_m": 10,
                    "source_unit": "m/s",
                    "stored_unit": "m/s",
                },
                "gfs_v10_ms": {
                    "source_variable": "v-component_of_wind_height_above_ground",
                    "height_m": 10,
                    "source_unit": "m/s",
                    "stored_unit": "m/s",
                },
                "gfs_wind_speed_10m_ms": {
                    "transform": "sqrt(u10^2 + v10^2)",
                    "stored_unit": "m/s",
                },
            },
            "availability_verified": False,
            "source_grib_sha256_exposed_by_tds": False,
            "subset_response_hashes_saved": True,
        },
        "outputs": {
            "governorate_period_features_parquet": output_record(
                feature_path, len(features)
            ),
            "training_cohort_parquet": output_record(cohort_path, len(joined)),
            "training_cohort_csv": output_record(cohort_csv_path, len(joined)),
            "governorate_period_features_csv": output_record(
                feature_csv_path, len(features)
            ),
            "spatial_weights_parquet": output_record(weights_path, len(weights)),
            "ncss_subset_manifest": output_record(files_manifest, len(file_inventory)),
        },
        "limitations": [
            "CAMS EAC4 target is modeled atmospheric reanalysis, not station truth.",
            "This cohort emulates CAMS reanalysis values using archived GFS forecasts.",
            "GFS feature anchor is the first native 3-hourly timestamp in each local period; "
            "it is not a weather-period mean.",
            "Historical provider publication/availability time for each archived GFS run "
            "is not established; point-in-time operational eligibility is false.",
            "NCSS exposes a subset NetCDF response; the original complete GRIB object hash "
            "is not exposed by the selected TDS route.",
            "No CHMESR or OpenAQ station measurements are used as labels.",
            "No operational AQI, health alert, model registry, ML Gold or deployment "
            "eligibility is implied.",
        ],
        "training_gate": {
            "task": "noaa_gfs_eac4_emulation_research",
            "training_approved": False,
            "separate_explicit_owner_approval_required": True,
            "operational_forecast_eligible": False,
        },
    }
    manifest_path = output_root / "manifest.json"
    manifest_path.write_text(
        json.dumps(cohort_manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "manifest": str(manifest_path.relative_to(ROOT)),
                "status": cohort_manifest["status"],
                "release_decision": cohort_manifest["release_decision"],
                "data_snapshot_id": snapshot_id,
                "row_summary": row_summary,
                "training_approved": False,
                "operational_forecast_eligible": False,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return cohort_manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", default="2024-01-01")
    parser.add_argument("--end-date", default="2025-12-31")
    parser.add_argument("--stride-days", type=int, default=7)
    parser.add_argument("--max-cycles", type=int, default=None)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--output-root", default=str(OUTPUT_ROOT))
    args = parser.parse_args()

    target_starts = weekly_target_starts(
        args.start_date, args.end_date, stride_days=args.stride_days
    )
    if args.max_cycles is not None:
        if args.max_cycles < 1:
            raise ValueError("--max-cycles must be >= 1")
        target_starts = target_starts[: args.max_cycles]
    if not target_starts:
        raise ValueError(
            "Date range does not contain a complete seven-day target window"
        )
    build_cohort(
        target_starts,
        Path(args.output_root).resolve(),
        workers=args.workers,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
