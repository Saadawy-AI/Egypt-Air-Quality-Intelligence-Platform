"""Fetch current NOAA GFS 0.25-degree weather and run the five-day EAQI research emulator.

The output is a research emulation of CAMS EAC4 modeled PM2.5/PM10,
not station truth or an operational Egyptian air-quality forecast.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time as time_module
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import eccodes
import numpy as np
import pandas as pd
import requests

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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.evaluation.noaa_gfs_spatial import (  # noqa: E402
    aggregate_grid_field,
    build_governorate_grid_weights,
)
from ml.inference.daily_aqi import calculate_daily_aqi  # noqa: E402
from ml.inference.predict_eaqi_five_day_research import (  # noqa: E402
    DEFAULT_MODEL_DIR,
    load_models,
    predict_frame,
)

CAIRO = ZoneInfo("Africa/Cairo")
UTC = timezone.utc
NOMADS_FILTER_URL = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"
NOMADS_INVENTORY_URL = "https://nomads.ncep.noaa.gov/gribfilter.php?ds=gfs_0p25"
# Prefer the legacy research-data location when present; this repository
# keeps the validated CAPMAS geometry in the Analytics_Data layer.
_LEGACY_GOVERNORATE_GEOJSON = (
    ROOT
    / "data/reference/geography/processed/capmas_governorates_2017_validated.geojson"
)
_CANONICAL_GOVERNORATE_GEOJSON = (
    ROOT / "06_Lakehouse_Storage/Analytics_Data/capmas_governorates_2017_validated.geojson"
)
GOVERNORATE_GEOJSON = (
    _LEGACY_GOVERNORATE_GEOJSON
    if _LEGACY_GOVERNORATE_GEOJSON.is_file()
    else _CANONICAL_GOVERNORATE_GEOJSON
)
MODEL_BUNDLE_PATH = DEFAULT_MODEL_DIR / "model_bundle.json"
OUTPUT_ROOT = ROOT / "data/processed/current_research_forecasts"
LEFT_LON, RIGHT_LON = 24.5, 37.5
TOP_LAT, BOTTOM_LAT = 31.8, 21.5
GRID_RESOLUTION_DEGREES = 0.25
MAX_MODEL_LEAD_HOURS = 138
HTTP_TIMEOUT = (15, 90)
REQUEST_PAUSE_SECONDS = 1.1

PERIODS = (
    ("morning", time(6), time(12), 0),
    ("midday", time(12), time(18), 0),
    ("evening_night", time(18), time(6), 1),
)
POLLUTANTS = ("PM25", "PM10")
EXCLUDED_GOVERNORATE_CODE = "11"
EXPECTED_MESSAGES = {
    ("2t", "heightAboveGround", 2): "gfs_t2m_k",
    ("10u", "heightAboveGround", 10): "gfs_u10_ms",
    ("10v", "heightAboveGround", 10): "gfs_v10_ms",
}
GOVERNORATE_CODES_26 = (
    "01",
    "02",
    "03",
    "04",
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


class SourceUnavailableError(RuntimeError):
    """Raised when no suitable current GFS cycle can be retrieved."""


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_iso(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("UTC timestamp must be timezone-aware")
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_grib_valid_time(data_date: int, data_time: int, lead_hours: int) -> datetime:
    origin = datetime.strptime(
        f"{int(data_date):08d}{int(data_time):04d}", "%Y%m%d%H%M"
    ).replace(tzinfo=UTC)
    return origin + timedelta(hours=int(lead_hours))


def ceil_to_gfs_three_hour_step(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Period start must be timezone-aware")
    stamp = value.astimezone(UTC)
    epoch = int(stamp.timestamp())
    cadence = 3 * 3600
    aligned = ((epoch + cadence - 1) // cadence) * cadence
    return datetime.fromtimestamp(aligned, tz=UTC)


def build_five_day_slots(
    target_start_date: date,
    run_origin_utc: datetime,
) -> list[dict[str, Any]]:
    """Build 15 non-overlapping Cairo-local period anchors for the model."""
    if run_origin_utc.tzinfo is None or run_origin_utc.utcoffset() is None:
        raise ValueError("GFS run origin must be timezone-aware")
    origin = run_origin_utc.astimezone(UTC)
    slots: list[dict[str, Any]] = []

    for day_offset in range(5):
        local_date = target_start_date + timedelta(days=day_offset)
        for period, start_clock, end_clock, end_day_offset in PERIODS:
            local_start = datetime.combine(local_date, start_clock, tzinfo=CAIRO)
            local_end_date = local_date + timedelta(days=end_day_offset)
            local_end = datetime.combine(local_end_date, end_clock, tzinfo=CAIRO)
            start_utc = local_start.astimezone(UTC)
            end_utc = local_end.astimezone(UTC)
            valid_utc = ceil_to_gfs_three_hour_step(start_utc)
            if valid_utc >= end_utc:
                raise ValueError(
                    f"No GFS 3-hour anchor exists inside {local_date}/{period}"
                )
            lead = int((valid_utc - origin).total_seconds() // 3600)
            if lead <= 0 or lead % 3:
                raise ValueError(f"Invalid GFS lead for {local_date}/{period}: {lead}")
            if lead > MAX_MODEL_LEAD_HOURS:
                raise ValueError(
                    f"Lead {lead}h exceeds the trained model's supported "
                    f"historical feature maximum of {MAX_MODEL_LEAD_HOURS}h"
                )
            slots.append(
                {
                    "target_date": local_date.isoformat(),
                    "period": period,
                    "interval_start_utc": utc_iso(start_utc),
                    "interval_end_utc": utc_iso(end_utc),
                    "forecast_origin_utc": utc_iso(origin),
                    "forecast_valid_time_utc": utc_iso(valid_utc),
                    "forecast_lead_hours": lead,
                    "forecast_run_id": origin.strftime("%Y%m%d%H"),
                }
            )

    if len(slots) != 15:
        raise AssertionError(f"Expected 15 period slots, got {len(slots)}")
    leads = [slot["forecast_lead_hours"] for slot in slots]
    if len(set(leads)) != 15:
        raise AssertionError("Expected 15 unique GFS forecast leads")
    return slots


def build_filter_params(origin: datetime, lead_hours: int) -> dict[str, str]:
    run_date = origin.astimezone(UTC).date()
    cycle = origin.astimezone(UTC).hour
    return {
        "file": f"gfs.t{cycle:02d}z.pgrb2.0p25.f{lead_hours:03d}",
        "var_TMP": "on",
        "var_UGRD": "on",
        "var_VGRD": "on",
        "lev_2_m_above_ground": "on",
        "lev_10_m_above_ground": "on",
        "subregion": "",
        "leftlon": str(LEFT_LON),
        "rightlon": str(RIGHT_LON),
        "toplat": str(TOP_LAT),
        "bottomlat": str(BOTTOM_LAT),
        "dir": f"/gfs.{run_date:%Y%m%d}/{cycle:02d}/atmos",
    }


def validate_grib_body(payload: bytes, request_label: str) -> None:
    if len(payload) < 1024:
        raise ValueError(f"Suspiciously small NOMADS payload for {request_label}")
    if not payload.startswith(b"GRIB") or not payload.endswith(b"7777"):
        preview = payload[:180].decode("utf-8", errors="replace")
        raise ValueError(
            f"NOMADS did not return a GRIB2 body for {request_label}: {preview}"
        )
    if payload[7] != 2:
        raise ValueError(f"Expected GRIB edition 2 for {request_label}")


def decode_grib_file(
    path: Path,
    slot: dict[str, Any],
) -> tuple[dict[str, np.ndarray], np.ndarray, np.ndarray, dict[str, Any]]:
    """Decode and validate the three required GFS messages using ecCodes."""
    fields: dict[str, np.ndarray] = {}
    common_lat_grid: np.ndarray | None = None
    common_lon_grid: np.ndarray | None = None
    message_metadata: list[dict[str, Any]] = []
    expected_valid = datetime.fromisoformat(
        slot["forecast_valid_time_utc"].replace("Z", "+00:00")
    )
    expected_origin = datetime.fromisoformat(
        slot["forecast_origin_utc"].replace("Z", "+00:00")
    )

    with path.open("rb") as stream:
        while True:
            handle = eccodes.codes_grib_new_from_file(stream)
            if handle is None:
                break
            try:
                short_name = str(eccodes.codes_get(handle, "shortName"))
                level_type = str(eccodes.codes_get(handle, "typeOfLevel"))
                level = int(eccodes.codes_get(handle, "level"))
                identity = (short_name, level_type, level)
                field_name = EXPECTED_MESSAGES.get(identity)
                if field_name is None:
                    continue
                if field_name in fields:
                    raise ValueError(f"Duplicate GFS GRIB message: {identity}")

                data_date = int(eccodes.codes_get(handle, "dataDate"))
                data_time = int(eccodes.codes_get(handle, "dataTime"))
                lead = int(eccodes.codes_get(handle, "forecastTime"))
                actual_origin = datetime.strptime(
                    f"{data_date:08d}{data_time:04d}", "%Y%m%d%H%M"
                ).replace(tzinfo=UTC)
                actual_valid = parse_grib_valid_time(data_date, data_time, lead)
                if actual_origin != expected_origin:
                    raise ValueError(
                        f"GRIB initialization mismatch: {actual_origin} "
                        f"!= {expected_origin}"
                    )
                if lead != int(slot["forecast_lead_hours"]):
                    raise ValueError(
                        f"GRIB lead mismatch: {lead} != {slot['forecast_lead_hours']}"
                    )
                if actual_valid != expected_valid:
                    raise ValueError(
                        f"GRIB valid-time mismatch: {actual_valid} != {expected_valid}"
                    )

                ni = int(eccodes.codes_get(handle, "Ni"))
                nj = int(eccodes.codes_get(handle, "Nj"))
                if ni < 10 or nj < 10:
                    raise ValueError(f"GRIB grid too small: Ni={ni}, Nj={nj}")
                values = np.asarray(
                    eccodes.codes_get_array(handle, "values"), dtype=float
                ).reshape(nj, ni)
                lat_grid = np.asarray(
                    eccodes.codes_get_array(handle, "latitudes"), dtype=float
                ).reshape(nj, ni)
                lon_grid = np.asarray(
                    eccodes.codes_get_array(handle, "longitudes"), dtype=float
                ).reshape(nj, ni)

                missing_value = float(eccodes.codes_get(handle, "missingValue"))
                if np.isfinite(missing_value):
                    values[np.isclose(values, missing_value)] = np.nan
                if not np.isfinite(values).any():
                    raise ValueError(f"All grid values are missing for {field_name}")
                if not np.allclose(lat_grid, lat_grid[:, :1], atol=1e-8):
                    raise ValueError(
                        "GFS grid is not a regular latitude/longitude grid"
                    )
                if not np.allclose(lon_grid, lon_grid[:1, :], atol=1e-8):
                    raise ValueError(
                        "GFS grid is not a regular latitude/longitude grid"
                    )

                if common_lat_grid is None:
                    common_lat_grid = lat_grid.copy()
                    common_lon_grid = lon_grid.copy()
                elif not (
                    np.array_equal(common_lat_grid, lat_grid)
                    and np.array_equal(common_lon_grid, lon_grid)
                ):
                    raise ValueError("GFS variables do not share an identical grid")

                units = str(eccodes.codes_get(handle, "units"))
                expected_units = "K" if field_name == "gfs_t2m_k" else "m s**-1"
                if units != expected_units:
                    raise ValueError(
                        f"Unexpected units for {field_name}: {units!r}; "
                        f"expected {expected_units!r}"
                    )
                fields[field_name] = values.copy()
                message_metadata.append(
                    {
                        "field": field_name,
                        "short_name": short_name,
                        "level_type": level_type,
                        "level": level,
                        "units": units,
                        "ni": ni,
                        "nj": nj,
                        "grid_type": str(eccodes.codes_get(handle, "gridType")),
                        "minimum_finite_value": float(np.nanmin(values)),
                        "maximum_finite_value": float(np.nanmax(values)),
                    }
                )
            finally:
                eccodes.codes_release(handle)

    if set(fields) != set(EXPECTED_MESSAGES.values()):
        raise ValueError(
            "Required GFS messages are missing. "
            f"Found {sorted(fields)}; expected {sorted(EXPECTED_MESSAGES.values())}"
        )
    if common_lat_grid is None or common_lon_grid is None:
        raise ValueError("No decoded GFS grid was found")
    return (
        fields,
        common_lat_grid[:, 0].copy(),
        common_lon_grid[0, :].copy(),
        {"messages": message_metadata},
    )


def fetch_grib(
    origin: datetime,
    slot: dict[str, Any],
    destination: Path,
    *,
    session: requests.Session,
) -> dict[str, Any]:
    lead = int(slot["forecast_lead_hours"])
    params = build_filter_params(origin, lead)
    retrieved_at = datetime.now(UTC)
    response = session.get(
        NOMADS_FILTER_URL,
        params=params,
        timeout=HTTP_TIMEOUT,
        headers={
            "User-Agent": "EAQI-research/1.0 (NOAA-GFS-0p25; source-lineage-capture)"
        },
    )
    response.raise_for_status()
    payload = response.content
    validate_grib_body(payload, params["file"])

    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_bytes(payload)
    temporary.replace(destination)

    metadata = {
        "provider": "NOAA/NCEP",
        "product": "GFS 0.25-degree operational forecast",
        "access_service": "NOMADS GRIB Filter",
        "dataset_date_utc": origin.astimezone(UTC).strftime("%Y%m%d"),
        "cycle_hour_utc": origin.astimezone(UTC).hour,
        "model_run_id": slot["forecast_run_id"],
        "source_file": params["file"],
        "source_directory": params["dir"],
        "request_url": response.url,
        "request_parameters": params,
        "http_status": int(response.status_code),
        "content_type": response.headers.get("Content-Type"),
        "content_length_header": response.headers.get("Content-Length"),
        "http_date_header": response.headers.get("Date"),
        "http_last_modified_header": response.headers.get("Last-Modified"),
        "http_etag": response.headers.get("ETag"),
        "retrieved_at_utc": utc_iso(retrieved_at),
        "provider_available_at_utc": None,
        "availability_verified": False,
        "availability_note": (
            "NOMADS response Date/retrieval time and GRIB initialization do not "
            "prove the original provider publication/availability timestamp."
        ),
        "forecast_initialization_utc": slot["forecast_origin_utc"],
        "forecast_valid_time_utc": slot["forecast_valid_time_utc"],
        "forecast_lead_hours": lead,
        "raw_grib2_path": str(destination.relative_to(ROOT)).replace("\\", "/"),
        "raw_grib2_bytes": len(payload),
        "raw_grib2_sha256": sha256_bytes(payload),
    }
    sidecar = destination.with_suffix(".json")
    sidecar.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    time_module.sleep(REQUEST_PAUSE_SECONDS)
    return metadata


def parse_and_store_slot(
    origin: datetime,
    slot: dict[str, Any],
    run_dir: Path,
    *,
    session: requests.Session,
) -> tuple[dict[str, np.ndarray], np.ndarray, np.ndarray, dict[str, Any]]:
    lead = int(slot["forecast_lead_hours"])
    grib_path = run_dir / "raw_grib" / f"gfs_f{lead:03d}.grib2"
    metadata_path = grib_path.with_suffix(".json")

    if grib_path.exists() and metadata_path.exists():
        sidecar = json.loads(metadata_path.read_text(encoding="utf-8"))
        if sha256_file(grib_path) != sidecar.get("raw_grib2_sha256"):
            raise ValueError(f"Stored GFS GRIB hash mismatch for lead {lead}")
        fields, latitudes, longitudes, decode_meta = decode_grib_file(grib_path, slot)
        return (
            fields,
            latitudes,
            longitudes,
            {
                "source": sidecar,
                "decode": decode_meta,
            },
        )

    source_meta = fetch_grib(origin, slot, grib_path, session=session)
    fields, latitudes, longitudes, decode_meta = decode_grib_file(grib_path, slot)
    source_meta["decode"] = decode_meta
    metadata_path.write_text(
        json.dumps(source_meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return (
        fields,
        latitudes,
        longitudes,
        {
            "source": source_meta,
            "decode": decode_meta,
        },
    )


def available_cycle_candidates(now_utc: datetime) -> list[datetime]:
    """Current UTC date; prefer 18Z/00Z, then unrepresented cycles as fallbacks."""
    candidates = []
    # Prefer 18Z then 00Z; both are represented in the approved cohort.
    # 12Z/06Z are fallbacks and are flagged as an input-cycle shift.
    for hour in (18, 0, 12, 6):
        if hour <= now_utc.hour:
            candidates.append(datetime.combine(now_utc.date(), time(hour), tzinfo=UTC))
    return candidates


def choose_latest_cycle_and_probe(
    target_start_date: date,
    now_utc: datetime,
    run_dir: Path,
    *,
    session: requests.Session,
) -> tuple[
    datetime,
    list[dict[str, Any]],
    dict[str, Any],
    dict[str, np.ndarray],
    np.ndarray,
    np.ndarray,
]:
    failures = []
    for origin in available_cycle_candidates(now_utc):
        try:
            slots = build_five_day_slots(target_start_date, origin)
            first_slot = slots[0]
            probe_path = (
                run_dir
                / "raw_grib"
                / (f"gfs_f{first_slot['forecast_lead_hours']:03d}.grib2")
            )
            source_meta = fetch_grib(origin, first_slot, probe_path, session=session)
            fields, latitudes, longitudes, decode_meta = decode_grib_file(
                probe_path, first_slot
            )
            source_meta["decode"] = decode_meta
            probe_path.with_suffix(".json").write_text(
                json.dumps(source_meta, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            return (
                origin,
                slots,
                source_meta,
                fields,
                latitudes,
                longitudes,
            )
        except Exception as exc:
            failures.append(
                {
                    "candidate_origin_utc": utc_iso(origin),
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            time_module.sleep(2.0)
    raise SourceUnavailableError(
        "No current-day GFS cycle passed download, GRIB2, run, lead and "
        f"grid validation. Candidate failures: {json.dumps(failures)}"
    )


def aggregate_slot_to_governorates(
    fields: dict[str, np.ndarray],
    latitudes: np.ndarray,
    longitudes: np.ndarray,
    weights: pd.DataFrame,
) -> pd.DataFrame:
    t2m = aggregate_grid_field(
        fields["gfs_t2m_k"], latitudes, longitudes, weights
    ).rename(columns={"value": "gfs_t2m_k"})
    u10 = aggregate_grid_field(
        fields["gfs_u10_ms"], latitudes, longitudes, weights
    ).rename(columns={"value": "gfs_u10_ms"})
    v10 = aggregate_grid_field(
        fields["gfs_v10_ms"], latitudes, longitudes, weights
    ).rename(columns={"value": "gfs_v10_ms"})

    result = (
        t2m[["governorate_code", "gfs_t2m_k"]]
        .merge(
            u10[["governorate_code", "gfs_u10_ms"]],
            on="governorate_code",
            validate="one_to_one",
        )
        .merge(
            v10[["governorate_code", "gfs_v10_ms"]],
            on="governorate_code",
            validate="one_to_one",
        )
    )
    names = weights[["governorate_code", "governorate_name"]].drop_duplicates()
    result = result.merge(names, on="governorate_code", validate="one_to_one")
    result["gfs_t2m_c"] = result["gfs_t2m_k"] - 273.15
    result["gfs_wind_speed_10m_ms"] = np.hypot(
        result["gfs_u10_ms"], result["gfs_v10_ms"]
    )
    if len(result) != 27:
        raise ValueError(f"Expected 27 governorate aggregates, got {len(result)}")
    if not np.isfinite(
        result[
            ["gfs_t2m_c", "gfs_u10_ms", "gfs_v10_ms", "gfs_wind_speed_10m_ms"]
        ].to_numpy(dtype=float)
    ).all():
        raise ValueError("Non-finite governorate GFS predictors were produced")
    return result


def build_feature_batch(
    slots: list[dict[str, Any]],
    model_feature_columns: list[str],
    weights: pd.DataFrame,
    run_dir: Path,
    origin: datetime,
    *,
    session: requests.Session,
    prefetched_first: tuple[
        dict[str, np.ndarray], np.ndarray, np.ndarray, dict[str, Any]
    ],
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    rows = []
    source_vintages = []
    prefetched = prefetched_first
    for index, slot in enumerate(slots):
        lead = int(slot["forecast_lead_hours"])
        if index == 0:
            fields, latitudes, longitudes, vintage = prefetched
        else:
            fields, latitudes, longitudes, vintage = parse_and_store_slot(
                origin, slot, run_dir, session=session
            )
        source_vintages.append(
            {
                "lead_hours": lead,
                "forecast_valid_time_utc": slot["forecast_valid_time_utc"],
                **vintage["source"],
                "decode": vintage["decode"],
            }
        )

        aggregated = aggregate_slot_to_governorates(
            fields, latitudes, longitudes, weights
        )
        valid_time = datetime.fromisoformat(
            slot["forecast_valid_time_utc"].replace("Z", "+00:00")
        )
        day_of_year = valid_time.astimezone(UTC).timetuple().tm_yday
        for record in aggregated.to_dict(orient="records"):
            governorate_code = str(record["governorate_code"]).zfill(2)
            if governorate_code == EXCLUDED_GOVERNORATE_CODE:
                continue
            row = {
                "governorate_code": governorate_code,
                "governorate_name": record["governorate_name"],
                "forecast_date": slot["target_date"],
                "period": slot["period"],
                "period_code": slot["period"].upper(),
                "forecast_origin_utc": slot["forecast_origin_utc"],
                "forecast_initialization_utc": slot["forecast_origin_utc"],
                "forecast_valid_time_utc": slot["forecast_valid_time_utc"],
                "forecast_lead_hours": lead,
                "forecast_lead_day": int(math.ceil(lead / 24)),
                "forecast_run_id": slot["forecast_run_id"],
                "gfs_source_file": vintage["source"]["source_file"],
                "gfs_raw_sha256": vintage["source"]["raw_grib2_sha256"],
                "gfs_retrieved_at_utc": vintage["source"]["retrieved_at_utc"],
                "gfs_provider_available_at_utc": None,
                "gfs_availability_verified": False,
                "gfs_t2m_c": float(record["gfs_t2m_c"]),
                "gfs_u10_ms": float(record["gfs_u10_ms"]),
                "gfs_v10_ms": float(record["gfs_v10_ms"]),
                "gfs_wind_speed_10m_ms": float(record["gfs_wind_speed_10m_ms"]),
                "day_of_year_sin": math.sin(2 * math.pi * day_of_year / 365.2425),
                "day_of_year_cos": math.cos(2 * math.pi * day_of_year / 365.2425),
            }
            for period, _, _, _ in PERIODS:
                row[f"period_{period}"] = int(slot["period"] == period)
            for code in GOVERNORATE_CODES_26:
                row[f"governorate_{code}"] = int(governorate_code == code)
            missing_features = set(model_feature_columns) - set(row)
            if missing_features:
                raise ValueError(
                    f"Feature builder did not populate model columns: "
                    f"{sorted(missing_features)}"
                )
            rows.append(row)

    frame = pd.DataFrame(rows)
    if len(frame) != 26 * 5 * 3:
        raise ValueError(f"Expected 390 governorate-period features, got {len(frame)}")
    if frame.duplicated(["governorate_code", "forecast_date", "period"]).any():
        raise ValueError("Duplicate governorate/date/period features")
    if frame["governorate_code"].nunique() != 26:
        raise ValueError("Feature batch does not cover the 26 target governorates")
    if frame["forecast_date"].nunique() != 5:
        raise ValueError("Feature batch does not cover five future Cairo-local dates")
    if set(frame["period"]) != {period[0] for period in PERIODS}:
        raise ValueError("Feature batch does not contain all three periods")
    feature_values = (
        frame[model_feature_columns]
        .apply(pd.to_numeric, errors="raise")
        .to_numpy(dtype=float)
    )
    if not np.isfinite(feature_values).all():
        raise ValueError("Feature batch contains null or non-finite model features")
    one_hot_periods = frame[
        ["period_morning", "period_midday", "period_evening_night"]
    ].sum(axis=1)
    if not one_hot_periods.eq(1).all():
        raise ValueError("Period one-hot feature contract failed")
    one_hot_governorates = frame[
        [f"governorate_{code}" for code in GOVERNORATE_CODES_26]
    ].sum(axis=1)
    if not one_hot_governorates.eq(1).all():
        raise ValueError("Governorate one-hot feature contract failed")
    if frame["forecast_lead_hours"].max() > MAX_MODEL_LEAD_HOURS:
        raise ValueError("Feature lead exceeds the trained cohort lead range")
    ordered = list(
        dict.fromkeys(
            [
                "governorate_code",
                "governorate_name",
                "forecast_date",
                "period",
                "period_code",
                "forecast_origin_utc",
                "forecast_initialization_utc",
                "forecast_valid_time_utc",
                "forecast_lead_hours",
                "forecast_lead_day",
                "forecast_run_id",
                "gfs_source_file",
                "gfs_raw_sha256",
                "gfs_retrieved_at_utc",
                "gfs_provider_available_at_utc",
                "gfs_availability_verified",
            ]
            + model_feature_columns
        )
    )
    return frame[ordered], source_vintages


def run_forecast(output_root: Path | None = None) -> dict[str, Any]:
    now_utc = datetime.now(UTC)
    now_cairo = now_utc.astimezone(CAIRO)
    target_start = now_cairo.date() + timedelta(days=1)
    output_parent = output_root or OUTPUT_ROOT
    output_parent.mkdir(parents=True, exist_ok=True)

    models_bundle = load_models()
    _, bundle = models_bundle
    feature_columns = list(bundle["feature_columns"])
    if len(feature_columns) != 37:
        raise ValueError(
            f"Expected the approved 37-feature model contract, got {len(feature_columns)}"
        )
    expected_governorate_features = {
        f"governorate_{code}" for code in GOVERNORATE_CODES_26
    }
    actual_governorate_features = {
        name for name in feature_columns if name.startswith("governorate_")
    }
    if actual_governorate_features != expected_governorate_features:
        raise ValueError(
            "Model governorate one-hot contract differs from the current product"
        )

    run_dir: Path | None = None
    session = requests.Session()
    try:
        chosen = None
        slot_failures = []
        for origin in available_cycle_candidates(now_utc):
            try:
                slots = build_five_day_slots(target_start, origin)
                run_id = origin.strftime("%Y%m%dT%H%MZ")
                run_dir = output_parent / (
                    f"eaqi_{target_start:%Y%m%d}_5day_gfs_{run_id}"
                )
                run_dir.mkdir(parents=True, exist_ok=True)
                first_slot = slots[0]
                first_path = (
                    run_dir
                    / "raw_grib"
                    / (f"gfs_f{first_slot['forecast_lead_hours']:03d}.grib2")
                )
                first_source = fetch_grib(
                    origin, first_slot, first_path, session=session
                )
                first_fields, first_lat, first_lon, first_decode = decode_grib_file(
                    first_path, first_slot
                )
                first_source["decode"] = first_decode
                first_path.with_suffix(".json").write_text(
                    json.dumps(first_source, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )

                # Probe the farthest required lead before accepting this run.
                # A recent cycle may have early forecast hours online while
                # later files are still being generated.
                last_slot = slots[-1]
                last_path = (
                    run_dir
                    / "raw_grib"
                    / (f"gfs_f{last_slot['forecast_lead_hours']:03d}.grib2")
                )
                last_source = fetch_grib(origin, last_slot, last_path, session=session)
                _, _, _, last_decode = decode_grib_file(last_path, last_slot)
                last_source["decode"] = last_decode
                last_path.with_suffix(".json").write_text(
                    json.dumps(last_source, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
                chosen = (
                    origin,
                    slots,
                    first_source,
                    first_fields,
                    first_lat,
                    first_lon,
                )
                break
            except Exception as exc:
                slot_failures.append(
                    {
                        "candidate_origin_utc": utc_iso(origin),
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
                if run_dir is not None and run_dir.exists():
                    # Candidate failed before being accepted; preserve no partial run.
                    import shutil

                    shutil.rmtree(run_dir, ignore_errors=True)
                run_dir = None
                time_module.sleep(2.0)

        if chosen is None or run_dir is None:
            raise SourceUnavailableError(
                "No current-day GFS cycle was available and valid for the "
                f"five-day model horizon: {json.dumps(slot_failures)}"
            )

        origin, slots, first_source, first_fields, first_lat, first_lon = chosen
        weights = build_governorate_grid_weights(
            first_lat,
            first_lon,
            GOVERNORATE_GEOJSON,
            resolution_degrees=GRID_RESOLUTION_DEGREES,
            minimum_coverage=0.995,
        )
        feature_batch, source_vintages = build_feature_batch(
            slots,
            feature_columns,
            weights,
            run_dir,
            origin,
            session=session,
            prefetched_first=(
                first_fields,
                first_lat,
                first_lon,
                {
                    "source": first_source,
                    "decode": first_source["decode"],
                },
            ),
        )
        feature_path = run_dir / "current_noaa_gfs_model_features.csv"
        feature_batch.to_csv(feature_path, index=False, encoding="utf-8-sig")

        model_input = pd.concat(
            [feature_batch.assign(pollutant=pollutant) for pollutant in POLLUTANTS],
            ignore_index=True,
        )
        predictions = predict_frame(
            model_input,
            models_bundle=models_bundle,
        )
        if len(predictions) != 780:
            raise ValueError(f"Expected 780 PM predictions, got {len(predictions)}")
        if set(predictions["pollutant"]) != set(POLLUTANTS):
            raise ValueError("PM2.5/PM10 predictions are not both present")
        if predictions["prediction_ug_m3"].isna().any():
            raise ValueError("Prediction batch contains missing concentration values")
        predictions["forecast_batch_id"] = run_dir.name
        predictions["forecast_run_id"] = origin.strftime("%Y%m%dT%H%MZ")
        predictions["forecast_initialization_utc"] = utc_iso(origin)
        predictions["source_provider"] = "NOAA/NCEP GFS 0.25-degree via NOMADS"
        predictions["source_provider_availability_verified"] = False
        predictions["operational_forecast_eligible"] = False
        predictions_path = run_dir / "pm25_pm10_five_day_research_predictions.csv"
        predictions.to_csv(predictions_path, index=False, encoding="utf-8-sig")

        daily_aqi = calculate_daily_aqi(predictions)
        if len(daily_aqi) != 26 * 5:
            raise ValueError(f"Expected 130 daily AQI rows, got {len(daily_aqi)}")
        daily_aqi["forecast_batch_id"] = run_dir.name
        daily_aqi["forecast_run_id"] = origin.strftime("%Y%m%dT%H%MZ")
        daily_aqi["forecast_initialization_utc"] = utc_iso(origin)
        daily_aqi["source_provider"] = "NOAA/NCEP GFS 0.25-degree via NOMADS"
        daily_aqi["source_provider_availability_verified"] = False
        daily_aqi["model_snapshot_id"] = bundle["data_snapshot_id"]
        daily_aqi["operational_forecast_eligible"] = False
        daily_aqi_path = run_dir / "daily_aqi_research_24h.csv"
        daily_aqi.to_csv(daily_aqi_path, index=False, encoding="utf-8-sig")

        by_pollutant = {}
        for pollutant, group in predictions.groupby("pollutant"):
            by_pollutant[pollutant] = {
                "rows": int(len(group)),
                "minimum_prediction_ug_m3": float(group["prediction_ug_m3"].min()),
                "maximum_prediction_ug_m3": float(group["prediction_ug_m3"].max()),
                "mean_prediction_ug_m3": float(group["prediction_ug_m3"].mean()),
            }
        run_manifest = {
            "schema_version": "1.0.0",
            "run_status": "SUCCESS_RESEARCH_EMULATION_ONLY",
            "generated_at_utc": utc_iso(datetime.now(UTC)),
            "forecast_batch_id": run_dir.name,
            "forecast_origin_utc": utc_iso(origin),
            "forecast_run_id": origin.strftime("%Y%m%dT%H%MZ"),
            "forecast_cycle_hour_utc": origin.hour,
            "target_date_start_cairo": target_start.isoformat(),
            "target_date_end_cairo": (target_start + timedelta(days=4)).isoformat(),
            "timezone": "Africa/Cairo",
            "governorates": 26,
            "excluded_governorate": "Damietta",
            "periods": {
                "morning": "06:00-12:00 Cairo local (6h)",
                "midday": "12:00-18:00 Cairo local (6h)",
                "evening_night": "18:00-06:00 next Cairo-local date (12h)",
            },
            "pollutants": list(POLLUTANTS),
            "forecast_days": 5,
            "feature_rows": int(len(feature_batch)),
            "prediction_rows": int(len(predictions)),
            "daily_aqi_rows": int(len(daily_aqi)),
            "forecast_lead_hours": sorted(
                int(value) for value in feature_batch["forecast_lead_hours"].unique()
            ),
            "source": {
                "provider": "NOAA/NCEP",
                "product": "GFS 0.25-degree operational forecast",
                "access_service": "NOMADS GRIB Filter",
                "source_independence_group": "noaa_gfs_model_family",
                "provider_availability_verified": False,
                "raw_source_vintages": source_vintages,
                "request_count": len(source_vintages),
            },
            "model": {
                "model_bundle": str(MODEL_BUNDLE_PATH.relative_to(ROOT)).replace(
                    "\\", "/"
                ),
                "snapshot_id": bundle["data_snapshot_id"],
                "model_status": bundle["status"],
                "feature_set_version": bundle["feature_set_version"],
                "historical_training_issue_hour_counts": {"00": 103, "18": 1},
                "selected_cycle_seen_in_training": origin.hour in {0, 18},
                "selected_cycle_note": (
                    "00Z/18Z cycles are represented in the historical cohort."
                    if origin.hour in {0, 18}
                    else "Selected cycle hour is absent from the historical training cohort; treat as an additional cycle-shift limitation."
                ),
                "model_files": {
                    pollutant: {
                        "path": bundle["models"][pollutant]["model_path"],
                        "sha256": bundle["models"][pollutant]["model_sha256"],
                        "algorithm": bundle["models"][pollutant]["selected_candidate"],
                    }
                    for pollutant in POLLUTANTS
                },
                "target_semantics": "CAMS_EAC4_MODELED_REANALYSIS_NOT_GROUND_OBSERVATION",
            },
            "prediction_summary": by_pollutant,
            "daily_aqi_summary": {
                "aqi_standard": "US_EPA_AQI_2024_PM_BREAKPOINTS",
                "not_official_egypt_aqi": True,
                "minimum_aqi": int(daily_aqi["aqi"].min()),
                "maximum_aqi": int(daily_aqi["aqi"].max()),
                "categories": {
                    str(key): int(value)
                    for key, value in daily_aqi["aqi_category"].value_counts().items()
                },
            },
            "output_artifacts": {
                "features_csv": {
                    "path": feature_path.relative_to(ROOT).as_posix(),
                    "rows": len(feature_batch),
                    "sha256": sha256_file(feature_path),
                },
                "predictions_csv": {
                    "path": predictions_path.relative_to(ROOT).as_posix(),
                    "rows": len(predictions),
                    "sha256": sha256_file(predictions_path),
                },
                "daily_aqi_csv": {
                    "path": daily_aqi_path.relative_to(ROOT).as_posix(),
                    "rows": len(daily_aqi),
                    "sha256": sha256_file(daily_aqi_path),
                },
            },
            "release_gates": {
                "forecast_run_and_lead_verified_from_grib": True,
                "raw_response_hashes_captured": True,
                "response_retrieval_timestamps_captured": True,
                "provider_availability_verified": False,
                "point_in_time_eligible": False,
                "operational_forecast_eligible": False,
                "station_ground_truth_validated": False,
                "official_egypt_aqi": False,
                "production_release_approved": False,
            },
            "limitations": [
                "The model predicts CAMS EAC4 modeled-reanalysis concentrations, not independent station measurements.",
                "Current GFS features are real forecast-model fields; original provider publication/availability time is not independently verified by this response.",
                "No PM concentration is filled or interpolated; only native GFS weather predictors are used.",
                "The daily AQI is a 24-hour derivation from the three period PM research predictions, using US EPA 2024 PM breakpoints; it is not an Egyptian national AQI declaration.",
                "This run is a research prototype and is not approved for public-health alerts or operational service.",
            ],
        }
        manifest_path = run_dir / "run_manifest.json"
        manifest_path.write_text(
            json.dumps(run_manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        manifest_sha256 = sha256_file(manifest_path)
        manifest_path.with_suffix(".sha256").write_text(
            f"{manifest_sha256}  {manifest_path.name}\n", encoding="ascii"
        )
        return {
            "status": run_manifest["run_status"],
            "forecast_batch_id": run_dir.name,
            "forecast_origin_utc": utc_iso(origin),
            "target_dates": [
                target_start.isoformat(),
                (target_start + timedelta(days=4)).isoformat(),
            ],
            "gfs_lead_min_hours": min(run_manifest["forecast_lead_hours"]),
            "gfs_lead_max_hours": max(run_manifest["forecast_lead_hours"]),
            "source_files": len(source_vintages),
            "feature_rows": len(feature_batch),
            "prediction_rows": len(predictions),
            "daily_aqi_rows": len(daily_aqi),
            "prediction_summary": by_pollutant,
            "daily_aqi_min": int(daily_aqi["aqi"].min()),
            "daily_aqi_max": int(daily_aqi["aqi"].max()),
            "provider_availability_verified": False,
            "operational_forecast_eligible": False,
            "selected_cycle_seen_in_training": origin.hour in {0, 18},
            "run_directory": str(run_dir),
            "manifest_path": str(manifest_path),
            "manifest_sha256": manifest_sha256,
        }
    finally:
        session.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-root",
        type=Path,
        default=OUTPUT_ROOT,
        help="Directory for immutable current forecast batches.",
    )
    args = parser.parse_args()
    summary = run_forecast(args.output_root)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
