"""Read-only audit of existing local evidence for the five-day EAQI ML product.

This script reads only local manifests, Parquet snapshots and existing audit JSON.
It does not call APIs, trigger ingestion, launch cloud jobs, or modify source data.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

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
sys.path.insert(0, str(ROOT))
CAIRO = ZoneInfo("Africa/Cairo")
AUDIT_INPUT = ROOT / "data/staging/ml_live_forecast_coverage_audit_20261209.json"
AQI_SNAPSHOT = ROOT / "data/analytics/aqi_snapshot.json"
SOURCE_REGISTRY = ROOT / "docs/reports/ML_SOURCE_REGISTRY_2026-12-10.json"
NOAA_MANIFEST = (
    ROOT / "data/staging/research/noaa_gfs_eac4_emulation_v1/manifest.approved.json"
)
NOAA_SUMMARY = (
    ROOT / "07_Machine_Learning/Models/research/noaa_gfs_eac4_emulation/"
    "76e967534c9224ec1f3f71100f165bf480e601ef0b87e501c55a6ce56030681e/"
    "research_emulation_training_summary.json"
)
CAMS_PANELS = [
    ROOT / "data/processed/ml_multisource_v9/"
    "cams_global_forecast_20261110_20261117_v3_forecast_panel.parquet",
    ROOT / "data/processed/ml_multisource_v9/"
    "cams_global_forecast_20261118_20261125_v1_forecast_panel.parquet",
]
BRONZE_ROOT = ROOT / "data/bronze"
OUTPUT_JSON = ROOT / "docs/reports/EAQI_FIVE_DAY_LOCAL_SOURCE_READINESS_2026-12-10.json"
OUTPUT_MD = ROOT / "docs/reports/EAQI_FIVE_DAY_LOCAL_SOURCE_READINESS_2026-12-10.md"


def load_json(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_hourly_source(rows: list[dict], variables: list[str]) -> dict:
    dates = sorted(
        {
            day.get("local_date")
            for governorate in rows
            for day in governorate.get("days", [])
            if day.get("local_date")
        }
    )
    result = {"governorates": len(rows), "variables": {}}
    for variable in variables:
        by_date = {}
        for local_date in dates:
            valid_rows = 0
            null_rows = 0
            complete_governorates = 0
            present_governorates = 0
            for governorate in rows:
                day = next(
                    (
                        item
                        for item in governorate.get("days", [])
                        if item.get("local_date") == local_date
                    ),
                    None,
                )
                if day is None:
                    continue
                present_governorates += 1
                valid = int((day.get("valid") or {}).get(variable, 0))
                nulls = int((day.get("nulls") or {}).get(variable, 0))
                valid_rows += valid
                null_rows += nulls
                if (
                    int(day.get("api_timestamp_count") or 0) == 24
                    and valid == 24
                    and nulls == 0
                ):
                    complete_governorates += 1
            by_date[local_date] = {
                "present_governorates": present_governorates,
                "governorates_with_24_valid_hours": complete_governorates,
                "valid_hour_rows": valid_rows,
                "null_hour_rows": null_rows,
                "expected_hour_rows_for_27_governorates": 27 * 24,
            }
        result["variables"][variable] = by_date
    return result


def audit_aqi_snapshot() -> dict | None:
    snapshot = load_json(AQI_SNAPSHOT)
    if snapshot is None:
        return None
    series = snapshot.get("series") or []
    forecast = [row for row in series if bool(row.get("is_forecast"))]
    return {
        "generated_at_cairo": snapshot.get("generated_at_cairo"),
        "latest_common_model_hour_cairo": snapshot.get(
            "latest_common_model_hour_cairo"
        ),
        "earliest_retrieval_cairo": snapshot.get("earliest_retrieval_cairo"),
        "latest_retrieval_cairo": snapshot.get("latest_retrieval_cairo"),
        "series_rows": len(series),
        "forecast_rows": len(forecast),
        "forecast_governorates": len(
            {str(row.get("governorate_code")) for row in forecast}
        ),
        "forecast_unique_times_cairo": len(
            {str(row.get("event_time_cairo", "")) for row in forecast}
        ),
        "first_forecast_event_time_cairo": min(
            (str(row.get("event_time_cairo", "")) for row in forecast),
            default=None,
        ),
        "latest_forecast_event_time_cairo": max(
            (str(row.get("event_time_cairo", "")) for row in forecast),
            default=None,
        ),
        "latest_forecast_event_time_utc_field": max(
            (str(row.get("event_time_utc", "")) for row in forecast),
            default=None,
        ),
        "source_sha256": sha256_file(AQI_SNAPSHOT),
    }


def audit_cams_panel(path: Path) -> dict:
    if not path.is_file():
        return {"path": path.relative_to(ROOT).as_posix(), "present": False}
    frame = pd.read_parquet(path)
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "present": True,
        "sha256": sha256_file(path),
        "rows": int(len(frame)),
        "governorates": int(frame["governorate_code"].nunique()),
        "pollutant_rows": {
            str(key): int(value)
            for key, value in frame["pollutant"].value_counts().items()
        },
        "lead_rows": {
            str(key): int(value)
            for key, value in frame["horizon_hours"].value_counts().items()
        },
        "rows_missing_model_run_id": int(frame["model_run_id"].isna().sum()),
        "rows_missing_retrieved_at": int(frame["retrieved_at_utc"].isna().sum()),
        "rows_missing_available_at": int(frame["available_at_utc"].isna().sum()),
        "availability_verified_rows": int(
            frame["availability_verified"].fillna(False).astype(bool).sum()
        ),
        "target_semantics": sorted(
            frame["target_semantics"].dropna().unique().tolist()
        ),
        "quality_status": sorted(frame["quality_status"].dropna().unique().tolist()),
        "cohorts": sorted(frame["source_cohort_id"].dropna().unique().tolist()),
    }


def audit_bronze_freshness() -> dict:
    result = {}
    for source in ("air_quality", "weather", "openaq_measurements"):
        source_path = BRONZE_ROOT / source
        partitions = (
            sorted(
                item.name.removeprefix("ingestion_date=")
                for item in source_path.glob("ingestion_date=*")
                if item.is_dir()
            )
            if source_path.exists()
            else []
        )
        result[source] = {
            "partition_count": len(partitions),
            "earliest_partition": partitions[0] if partitions else None,
            "latest_partition": partitions[-1] if partitions else None,
        }
    return result


def audit_governorate_location_quality() -> dict:
    from shapely.geometry import Point, shape

    from ingestion.config.governorates import GOVERNORATES

    geojson_path = ROOT / "data/analytics/capmas_governorates_2017_validated.geojson"
    geojson = load_json(geojson_path)
    if geojson is None:
        raise FileNotFoundError(
            f"CAPMAS governorate geometry is missing: {geojson_path}"
        )

    normalize = lambda value: "".join(  # noqa: E731
        character for character in str(value).lower() if character.isalnum()
    )
    aliases = {
        "sharkia": "sharqia",
        "northsinai": "northsinia",
        "southsinai": "southsinia",
    }
    geometries = {
        normalize(feature["properties"]["governorate_name_en"]): shape(
            feature["geometry"]
        )
        for feature in geojson.get("features", [])
    }
    seen = {}
    duplicates = []
    per_governorate = []
    for name, item in GOVERNORATES.items():
        coordinate = (float(item["latitude"]), float(item["longitude"]))
        normalized_name = aliases.get(normalize(name), normalize(name))
        geometry = geometries.get(normalized_name)
        if geometry is None:
            inside = False
            status = "GEOMETRY_NOT_MATCHED"
        else:
            point = Point(coordinate[1], coordinate[0])
            inside = bool(geometry.covers(point))
            status = "INSIDE_CAPMAS_POLYGON" if inside else "OUTSIDE_CAPMAS_POLYGON"

        if coordinate in seen:
            duplicates.append(
                {
                    "governorate_a": seen[coordinate],
                    "governorate_b": name,
                    "latitude": coordinate[0],
                    "longitude": coordinate[1],
                }
            )
        else:
            seen[coordinate] = name
        per_governorate.append(
            {
                "governorate": name,
                "latitude": coordinate[0],
                "longitude": coordinate[1],
                "capmas_match": geometry is not None,
                "inside_capmas_polygon": inside,
                "status": status,
            }
        )

    return {
        "governorates": len(per_governorate),
        "unique_lookup_coordinates": len(seen),
        "duplicate_lookup_coordinates": duplicates,
        "inside_capmas_polygon_count": sum(
            bool(item["inside_capmas_polygon"]) for item in per_governorate
        ),
        "outside_or_unmatched": [
            item for item in per_governorate if not item["inside_capmas_polygon"]
        ],
        "all_27_inside_capmas_polygons": (
            len(per_governorate) == 27
            and all(item["inside_capmas_polygon"] for item in per_governorate)
        ),
        "per_governorate": per_governorate,
        "capmas_geojson_sha256": sha256_file(geojson_path),
    }


def main() -> int:
    live_audit = load_json(AUDIT_INPUT)
    if live_audit is None:
        raise FileNotFoundError(f"Required local audit file is missing: {AUDIT_INPUT}")
    registry = load_json(SOURCE_REGISTRY) or {}
    noaa_manifest = load_json(NOAA_MANIFEST) or {}
    noaa_summary = load_json(NOAA_SUMMARY) or {}

    air = audit_hourly_source(
        live_audit["sources"].get("air_quality", []),
        ["pm2_5", "us_aqi"],
    )
    weather = audit_hourly_source(
        live_audit["sources"].get("weather", []),
        ["temperature_2m", "relative_humidity_2m", "wind_speed_10m", "precipitation"],
    )
    result = {
        "audit_name": "EAQI five-day local source readiness",
        "generated_at_cairo": datetime.now(CAIRO).isoformat(),
        "mode": "read_only_local_files_only",
        "no_external_api_calls": True,
        "no_cloud_actions": True,
        "no_training": True,
        "source_registry": {
            "manifest_dataset_count": registry.get("manifest_dataset_count"),
            "source_family_counts": registry.get("source_family_counts"),
            "manifest_status_counts": registry.get("manifest_status_counts"),
            "registry_sha256": sha256_file(SOURCE_REGISTRY)
            if SOURCE_REGISTRY.exists()
            else None,
        },
        "existing_open_meteo_coverage_audit": {
            "retrieved_at_utc": live_audit.get("retrieved_at_utc"),
            "requested_forecast_days": live_audit.get("requested_forecast_days"),
            "governorate_count": live_audit.get("governorate_count"),
            "air_quality": air,
            "weather": weather,
            "interpretation": (
                "Historical evidence only. It is not a current refresh. "
                "Weather completeness does not imply pollutant completeness."
            ),
            "input_sha256": sha256_file(AUDIT_INPUT),
        },
        "current_local_aqi_gold_snapshot": audit_aqi_snapshot(),
        "cams_global_forecast_panels": [audit_cams_panel(path) for path in CAMS_PANELS],
        "approved_noaa_gfs_eac4_research_emulation": {
            "data_snapshot_id": noaa_manifest.get("data_snapshot_id"),
            "target_semantics": noaa_manifest.get("target_semantics"),
            "operational_forecast_eligible": noaa_manifest.get(
                "operational_forecast_eligible"
            ),
            "availability_time_utc_verified": noaa_manifest.get(
                "availability_time_utc_verified"
            ),
            "feature_count": len(noaa_manifest.get("feature_columns") or []),
            "rows": (noaa_manifest.get("row_summary") or {}).get("rows"),
            "governorates": (noaa_manifest.get("row_summary") or {}).get(
                "governorates"
            ),
            "maximum_forecast_lead_hours": (noaa_manifest.get("row_summary") or {}).get(
                "forecast_lead_hours_max"
            ),
            "training_summary_sha256": (
                sha256_file(NOAA_SUMMARY) if NOAA_SUMMARY.exists() else None
            ),
            "test_metrics": {
                pollutant: payload.get("test_metrics")
                for pollutant, payload in (noaa_summary.get("models") or {}).items()
            },
        },
        "bronze_partition_freshness": audit_bronze_freshness(),
        "governorate_location_quality": audit_governorate_location_quality(),
        "release_disposition": {
            "five_day_operational_forecast_ready": False,
            "reason_codes": [
                "existing_open_meteo_air_quality_archive_does_not_prove_five_complete_future_days",
                "cams_global_forecast_panels_only_include_24h_and_48h_samples",
                "cams_global_forecast_panels_cover_26_of_27_governorates",
                "cams_global_forecast_panel_run_and_availability_lineage_is_missing",
                "noaa_gfs_eac4_emulator_targets_modeled_reanalysis_and_is_pit_blocked",
                "current_open_meteo_bronze_partitions_are_not_a_fresh_daily_five_day_snapshot",
            ],
        },
    }

    OUTPUT_JSON.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    markdown = [
        "# EAQI Five-Day Local Source Readiness",
        "",
        f"- Generated (Cairo): {result['generated_at_cairo']}",
        f"- Evidence audit timestamp: {live_audit.get('retrieved_at_utc')}",
        "- Scope: read-only local files; no API, ingestion, training, or cloud actions.",
        "",
        "## Readiness decision",
        "",
        "**Five-day operational prediction is not ready from the currently stored evidence.**",
        "",
        "## Existing Open-Meteo coverage evidence",
        "",
        "The live audit below was retrieved on 2026-12-09 and is historical evidence, not a current refresh.",
        "That audit queried PM2.5 and US AQI, but did not provide equivalent PM10 hourly coverage evidence.",
        "",
        "| Local date | PM2.5 governorates with 24 valid hours | PM2.5 valid hourly rows / 648 | Weather variables |",
        "|---|---:|---:|---|",
    ]
    all_dates = sorted(air["variables"].get("pm2_5", {}))
    for local_date in all_dates:
        pm = air["variables"]["pm2_5"][local_date]
        weather_complete = all(
            weather["variables"][variable].get(local_date, {}).get("valid_hour_rows", 0)
            == 648
            for variable in (
                "temperature_2m",
                "relative_humidity_2m",
                "wind_speed_10m",
                "precipitation",
            )
        )
        markdown.append(
            f"| {local_date} | {pm['governorates_with_24_valid_hours']}/27 "
            f"| {pm['valid_hour_rows']}/648 | "
            f"{'648/648 complete' if weather_complete else 'incomplete'} |"
        )

    snapshot_report = result.get("current_local_aqi_gold_snapshot") or {}
    markdown.extend(
        [
            "",
            "## Latest local AQI Gold snapshot",
            "",
            f"- Snapshot generated (Cairo): {snapshot_report.get('generated_at_cairo')}",
            f"- Latest common model hour (Cairo): {snapshot_report.get('latest_common_model_hour_cairo')}",
            f"- Forecast rows: {snapshot_report.get('forecast_rows')} across "
            f"{snapshot_report.get('forecast_governorates')} governorates",
            f"- Forecast timestamps: {snapshot_report.get('forecast_unique_times_cairo')} hourly points across {snapshot_report.get('forecast_governorates')} governorates",
            f"- Forecast window (Cairo): {snapshot_report.get('first_forecast_event_time_cairo')} to {snapshot_report.get('latest_forecast_event_time_cairo')}",
            "- Existing snapshot is not a five-day forecast; its local series has only the stored hourly horizon.",
            "",
        ]
    )
    markdown.extend(
        [
            "",
            "## CAMS Global Forecast local panels",
            "",
            "| Cohort panel | Rows | Governorates | PM2.5 / PM10 | Forecast leads | Verified availability rows |",
            "|---|---:|---:|---:|---|---:|",
        ]
    )
    for panel in result["cams_global_forecast_panels"]:
        if not panel.get("present"):
            markdown.append(f"| {panel['path']} | missing | — | — | — | — |")
            continue
        pollutant_values = ", ".join(
            f"{key}: {value}" for key, value in panel["pollutant_rows"].items()
        )
        lead_values = ", ".join(
            f"{key}h: {value}" for key, value in panel["lead_rows"].items()
        )
        markdown.append(
            f"| {Path(panel['path']).name} | {panel['rows']} | {panel['governorates']} "
            f"| {pollutant_values} | {lead_values} | {panel['availability_verified_rows']} |"
        )
    markdown.extend(
        [
            "",
            "## NOAA GFS → CAMS EAC4 research emulator",
            "",
            f"- Snapshot: {noaa_manifest.get('data_snapshot_id')}",
            f"- Target semantics: {noaa_manifest.get('target_semantics')}",
            f"- Rows / governorates / features: "
            f"{(noaa_manifest.get('row_summary') or {}).get('rows')} / "
            f"{(noaa_manifest.get('row_summary') or {}).get('governorates')} / "
            f"{len(noaa_manifest.get('feature_columns') or [])}",
            f"- Maximum archived GFS lead: {(noaa_manifest.get('row_summary') or {}).get('forecast_lead_hours_max')} hours",
            f"- Operationally eligible: {noaa_manifest.get('operational_forecast_eligible')}",
            "",
            "## Local freshness and geography notes",
            "",
            f"- Bronze partitions: {json.dumps(result['bronze_partition_freshness'], ensure_ascii=False)}",
            f"- Governorate lookup-location quality: {result['governorate_location_quality']['inside_capmas_polygon_count']}/27 inside matching CAPMAS 2017 polygons",
            f"- Duplicate lookup coordinates: {json.dumps(result['governorate_location_quality']['duplicate_lookup_coordinates'], ensure_ascii=False)}",
            f"- Outside/unmatched locations: {json.dumps(result['governorate_location_quality']['outside_or_unmatched'], ensure_ascii=False)}",
            "",
            "## Required gates before inference",
            "",
            "- Obtain a fresh, response-bound, per-governorate PM2.5 and PM10 forecast input set with complete period coverage.",
            "- Qualify source initialization, run ID, retrieval time, provider availability time, and exact response hash.",
            "- Keep the validated CAPMAS polygon-membership check in CI for all 27 governorate lookup coordinates.",
            "- Keep EAC4 emulator output separate from station-observation or provider-forecast semantics.",
            "- Validate shared feature schema and temporal backtesting before any public prediction is shown.",
            "- Show only complete dates; never fill missing concentration values.",
            "",
            "## Machine-readable evidence",
            "",
            OUTPUT_JSON.relative_to(ROOT).as_posix(),
            "",
        ]
    )
    OUTPUT_MD.write_text("\n".join(markdown), encoding="utf-8")
    print(
        json.dumps(
            {
                "json_report": OUTPUT_JSON.relative_to(ROOT).as_posix(),
                "markdown_report": OUTPUT_MD.relative_to(ROOT).as_posix(),
                "five_day_operational_forecast_ready": False,
                "reasons": result["release_disposition"]["reason_codes"],
                "cams_panels": result["cams_global_forecast_panels"],
                "governorate_location_quality": {
                    "inside_capmas_polygon_count": result[
                        "governorate_location_quality"
                    ]["inside_capmas_polygon_count"],
                    "duplicate_lookup_coordinates": result[
                        "governorate_location_quality"
                    ]["duplicate_lookup_coordinates"],
                    "outside_or_unmatched": result["governorate_location_quality"][
                        "outside_or_unmatched"
                    ],
                },
            },
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
