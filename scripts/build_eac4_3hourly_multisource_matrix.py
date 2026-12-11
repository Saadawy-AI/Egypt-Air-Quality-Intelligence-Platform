"""Build native 3-hourly EAC4 source panels and a provenance-bound research matrix."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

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
STAGING = ROOT / "data/staging/research"
OUT = ROOT / "data/processed/ml_multisource_v4"
REGISTRY_PATH = OUT / "panel_manifest.json"
REPORT_PATH = ROOT / "docs/reports/ML_MULTI_SOURCE_PANEL_BUILD_2026-12-10.md"

SINGLE_VARIABLES = ["pm1", "t2m", "d2m", "u10", "v10", "msl", "duaod550", "aod550"]
GAS_VARIABLES = ["co", "no2", "no", "go3", "so2"]
UNIT_MAP = {
    "pm1": "ug m-3",
    "t2m": "degC",
    "d2m": "degC",
    "u10": "m s-1",
    "v10": "m s-1",
    "msl": "hPa",
    "duaod550": "1",
    "aod550": "1",
    "co": "kg kg-1",
    "no2": "kg kg-1",
    "no": "kg kg-1",
    "go3": "kg kg-1",
    "so2": "kg kg-1",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_manifest(path: Path) -> tuple[dict, str]:
    raw = path.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def panel_write(name: str, frame: pd.DataFrame) -> dict:
    path = OUT / f"{name}.parquet"
    frame.to_parquet(path, index=False)
    return {
        "file": path.relative_to(ROOT).as_posix(),
        "rows": int(len(frame)),
        "columns": list(frame.columns),
        "sha256": sha256(path),
        "bytes": path.stat().st_size,
    }


def normalize_target(year: int, pollutant: str) -> tuple[pd.DataFrame, dict]:
    if pollutant == "PM25":
        folder = STAGING / f"cams_eac4_full_year_{year}"
        filename = (
            "governorate_pm25_3hourly_all_months_leap_corrected.csv"
            if year == 2024
            else "governorate_pm25_3hourly_all_months.csv"
        )
        value_col = "pm25_ug_m3"
    else:
        folder = STAGING / f"cams_eac4_pm10_full_year_{year}"
        filename = (
            "governorate_pm10_3hourly_all_months_leap_corrected.csv"
            if year == 2024
            else "governorate_pm10_3hourly_all_months.csv"
        )
        value_col = "pm10_ug_m3"
    path = folder / filename
    _, manifest_sha = read_manifest(folder / "manifest.json")
    frame = pd.read_csv(path)
    frame["valid_time_utc"] = pd.to_datetime(frame["valid_time"], utc=True)
    frame["governorate_code"] = frame["governorate_code"].astype(str).str.zfill(2)
    frame["pollutant_code"] = pollutant
    frame["value_standardized"] = pd.to_numeric(frame[value_col], errors="coerce")
    frame["unit"] = "ug/m3"
    frame["source_name"] = "CAMS"
    frame["source_product"] = "CAMS Global EAC4 Reanalysis"
    frame["source_cohort_id"] = f"cams_eac4_{year}_3hourly"
    frame["source_record_id"] = (
        frame["valid_time_utc"].astype(str)
        + ":"
        + frame["governorate_code"]
        + ":"
        + pollutant
    )
    frame["target_semantics"] = "reanalysis_pollutant_output"
    frame["record_role"] = "label"
    frame["model_code"] = "cams_eac4"
    frame["model_level"] = "surface"
    frame["spatial_support_type"] = "governorate_aggregate"
    frame["availability_verified"] = False
    frame["available_at_utc"] = pd.NaT
    frame["retrieved_at_utc"] = pd.NaT
    frame["prediction_origin_utc"] = pd.NaT
    frame["quality_status"] = np.where(
        pd.to_numeric(frame["spatial_coverage_ratio"], errors="coerce") >= 0.999,
        "spatial_coverage_qualified_research_only",
        "spatial_coverage_below_0_999",
    )
    frame["source_manifest_sha256"] = manifest_sha
    frame["source_artifact_sha256"] = sha256(path)
    selected = frame[
        [
            "source_name",
            "source_product",
            "source_cohort_id",
            "source_record_id",
            "target_semantics",
            "record_role",
            "model_code",
            "model_level",
            "pollutant_code",
            "governorate_code",
            "governorate_name",
            "valid_time_utc",
            "local_time",
            "local_date",
            "local_hour",
            "spatial_support_type",
            "spatial_coverage_ratio",
            "matched_grid_cells",
            "value_standardized",
            "unit",
            "quality_status",
            "availability_verified",
            "available_at_utc",
            "retrieved_at_utc",
            "prediction_origin_utc",
            "source_manifest_sha256",
            "source_artifact_sha256",
            "source_month",
        ]
    ].copy()
    return selected, {
        "path": path,
        "manifest_sha256": manifest_sha,
        "artifact_sha256": sha256(path),
        "rows": len(selected),
    }


def normalize_auxiliary(year: int, group: str) -> tuple[pd.DataFrame, dict]:
    folder = STAGING / "cams_eac4_additional_governorate_aggregation_2024_2025"
    path = (
        folder
        / str(year)
        / (
            "single_governorate_3hourly.parquet"
            if group == "single"
            else "gases_governorate_3hourly.parquet"
        )
    )
    _, manifest_sha = read_manifest(folder / "manifest.json")
    frame = pd.read_parquet(path)
    variables = SINGLE_VARIABLES if group == "single" else GAS_VARIABLES
    missing = sorted(set(variables) - set(frame.columns))
    if missing:
        raise RuntimeError(f"{path.name}: missing auxiliary variables {missing}")
    id_cols = [
        "valid_time",
        "governorate_code",
        "governorate_name",
        "spatial_coverage_ratio",
        "matched_grid_cells",
        "local_date",
        "local_hour",
        "year",
        "source_group",
    ]
    long = (
        frame.melt(
            id_vars=id_cols,
            value_vars=variables,
            var_name="variable_code",
            value_name="value_standardized",
        )
        .dropna(subset=["value_standardized"])
        .copy()
    )
    long["valid_time_utc"] = pd.to_datetime(long["valid_time"], utc=True)
    long["governorate_code"] = long["governorate_code"].astype(str).str.zfill(2)
    long["source_name"] = "CAMS"
    long["source_product"] = "CAMS Global EAC4 Reanalysis"
    long["source_cohort_id"] = f"cams_eac4_{year}_3hourly_{group}"
    long["source_record_id"] = (
        long["valid_time_utc"].astype(str)
        + ":"
        + long["governorate_code"]
        + ":"
        + long["variable_code"]
    )
    if group == "gases":
        long["target_semantics"] = "reanalysis_trace_gas_output"
        model_level = 60
    else:
        long["target_semantics"] = long["variable_code"].map(
            {
                "pm1": "reanalysis_pollutant_output",
                "t2m": "reanalysis_weather_output",
                "d2m": "reanalysis_weather_output",
                "u10": "reanalysis_weather_output",
                "v10": "reanalysis_weather_output",
                "msl": "reanalysis_weather_output",
                "aod550": "reanalysis_aerosol_output",
                "duaod550": "reanalysis_aerosol_output",
            }
        )
        model_level = "surface"
    long["record_role"] = "predictor"
    long["model_code"] = "cams_eac4"
    long["model_level"] = model_level
    long["unit"] = long["variable_code"].map(UNIT_MAP)
    long["spatial_support_type"] = "governorate_aggregate"
    long["availability_verified"] = False
    long["available_at_utc"] = pd.NaT
    long["retrieved_at_utc"] = pd.NaT
    long["prediction_origin_utc"] = pd.NaT
    long["quality_status"] = np.where(
        pd.to_numeric(long["spatial_coverage_ratio"], errors="coerce") >= 0.999,
        "spatial_coverage_qualified_research_only",
        "spatial_coverage_below_0_999",
    )
    long["source_manifest_sha256"] = manifest_sha
    long["source_artifact_sha256"] = sha256(path)
    selected = long[
        [
            "source_name",
            "source_product",
            "source_cohort_id",
            "source_record_id",
            "target_semantics",
            "record_role",
            "model_code",
            "model_level",
            "variable_code",
            "governorate_code",
            "governorate_name",
            "valid_time_utc",
            "local_date",
            "local_hour",
            "spatial_support_type",
            "spatial_coverage_ratio",
            "matched_grid_cells",
            "value_standardized",
            "unit",
            "quality_status",
            "availability_verified",
            "available_at_utc",
            "retrieved_at_utc",
            "prediction_origin_utc",
            "source_manifest_sha256",
            "source_artifact_sha256",
        ]
    ].copy()
    return selected, {
        "path": path,
        "manifest_sha256": manifest_sha,
        "artifact_sha256": sha256(path),
        "rows": len(selected),
    }


def main() -> None:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    if registry.get("status") != "RESEARCH_PREPARATION_ONLY_NOT_TRAINING_APPROVAL":
        raise RuntimeError("Unexpected base registry status")

    target_parts, target_meta = [], []
    for year in (2024, 2025):
        for pollutant in ("PM25", "PM10"):
            frame, meta = normalize_target(year, pollutant)
            target_parts.append(frame)
            target_meta.append(meta)
    targets = pd.concat(target_parts, ignore_index=True)
    if targets.duplicated(
        ["valid_time_utc", "governorate_code", "pollutant_code"]
    ).any():
        raise RuntimeError("Duplicate EAC4 target grain detected")
    target_panel_meta = panel_write("eac4_reanalysis_3hourly_targets", targets)

    single_parts, gas_parts, auxiliary_meta = [], [], []
    for year in (2024, 2025):
        single, single_meta = normalize_auxiliary(year, "single")
        gases, gas_meta = normalize_auxiliary(year, "gases")
        single_parts.append(single)
        gas_parts.append(gases)
        auxiliary_meta.extend([single_meta, gas_meta])
    single_long = pd.concat(single_parts, ignore_index=True)
    gas_long = pd.concat(gas_parts, ignore_index=True)
    if single_long.duplicated(
        ["valid_time_utc", "governorate_code", "variable_code"]
    ).any():
        raise RuntimeError("Duplicate EAC4 single-level auxiliary grain detected")
    if gas_long.duplicated(
        ["valid_time_utc", "governorate_code", "variable_code"]
    ).any():
        raise RuntimeError("Duplicate EAC4 trace-gas auxiliary grain detected")
    single_meta = panel_write("eac4_reanalysis_3hourly_single_level", single_long)
    gas_meta = panel_write("eac4_reanalysis_3hourly_trace_gases_level60", gas_long)

    target_wide = targets.pivot(
        index=["valid_time_utc", "governorate_code", "governorate_name"],
        columns="pollutant_code",
        values="value_standardized",
    ).reset_index()
    target_wide.columns.name = None
    target_wide = target_wide.rename(
        columns={
            "PM25": "target_pm25_reanalysis_ug_m3",
            "PM10": "target_pm10_reanalysis_ug_m3",
        }
    )
    single_wide = single_long.pivot(
        index=["valid_time_utc", "governorate_code"],
        columns="variable_code",
        values="value_standardized",
    ).reset_index()
    single_wide.columns.name = None
    gas_wide = gas_long.pivot(
        index=["valid_time_utc", "governorate_code"],
        columns="variable_code",
        values="value_standardized",
    ).reset_index()
    gas_wide.columns.name = None
    matrix = target_wide.merge(
        single_wide,
        on=["valid_time_utc", "governorate_code"],
        how="left",
        validate="one_to_one",
    )
    matrix = matrix.merge(
        gas_wide,
        on=["valid_time_utc", "governorate_code"],
        how="left",
        validate="one_to_one",
    )
    matrix["source_name"] = "CAMS"
    matrix["source_product"] = (
        "CAMS Global EAC4 Reanalysis multi-variable research matrix"
    )
    matrix["source_cohort_id"] = "cams_eac4_3hourly_2024_2025"
    matrix["target_semantics"] = "reanalysis_pollutant_output"
    matrix["feature_semantics"] = "reanalysis_weather_aerosol_and_trace_gas_outputs"
    matrix["record_role"] = "research_matrix"
    matrix["model_code"] = "cams_eac4"
    matrix["model_level_trace_gases"] = 60
    matrix["spatial_support_type"] = "governorate_aggregate"
    matrix["availability_verified"] = False
    matrix["point_in_time_eligible"] = False
    matrix["quality_status"] = "research_only_modeled_reanalysis"
    matrix["target_pm25_unit"] = "ug/m3"
    matrix["target_pm10_unit"] = "ug/m3"
    for variable, unit in UNIT_MAP.items():
        matrix[f"{variable}_unit"] = unit
    matrix["source_lineage"] = (
        "CAMS EAC4 source files; per-source checksums recorded in panel manifest"
    )
    matrix_meta = panel_write("eac4_reanalysis_3hourly_fused_research_matrix", matrix)

    new_panels = {
        "eac4_reanalysis_3hourly_targets": target_panel_meta,
        "eac4_reanalysis_3hourly_single_level": single_meta,
        "eac4_reanalysis_3hourly_trace_gases_level60": gas_meta,
        "eac4_reanalysis_3hourly_fused_research_matrix": matrix_meta,
    }
    registry["panels"].update(new_panels)
    registry["schema_version"] = "1.1"
    registry["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    registry["source_artifact_lineage"] = {
        "target_artifacts": [
            {
                "path": m["path"].relative_to(ROOT).as_posix(),
                "sha256": m["artifact_sha256"],
                "manifest_sha256": m["manifest_sha256"],
                "rows": m["rows"],
            }
            for m in target_meta
        ],
        "auxiliary_artifacts": [
            {
                "path": m["path"].relative_to(ROOT).as_posix(),
                "sha256": m["artifact_sha256"],
                "manifest_sha256": m["manifest_sha256"],
                "rows": m["rows"],
            }
            for m in auxiliary_meta
        ],
    }
    registry["policies"]["eac4_3hourly_fused_matrix_is_research_only"] = True
    registry["policies"]["eac4_3hourly_fused_matrix_ground_truth"] = False
    registry["policies"]["eac4_trace_gases_preserve_model_level_60"] = True
    REGISTRY_PATH.write_text(
        json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    report = [
        "",
        "## Native 3-hourly EAC4 integration addendum",
        "",
        f"- EAC4 3-hourly PM2.5/PM10 target rows: {len(targets):,}.",
        f"- EAC4 3-hourly single-level PM1/weather/AOD rows: {len(single_long):,}.",
        f"- EAC4 3-hourly model-level-60 trace-gas rows: {len(gas_long):,}.",
        f"- Fused research matrix rows: {len(matrix):,}; columns: {len(matrix.columns)}.",
        "- The matrix uses exact valid_time_utc and governorate grain. PM2.5/PM10 targets remain separately named; PM1, meteorology, AOD and level-60 gases remain distinct features with native units.",
        "- All EAC4 fields remain retrospective modeled reanalysis, not independent ground truth and not PIT operational predictors.",
        "- No training, tuning, cloud action, deployment, registry write, Git commit or push was performed.",
        "",
        "| New panel | Rows | SHA-256 |",
        "|---|---:|---|",
        *[
            f"| {name} | {meta['rows']} | {meta['sha256']} |"
            for name, meta in new_panels.items()
        ],
        "",
    ]
    with REPORT_PATH.open("a", encoding="utf-8") as stream:
        stream.write("\n".join(report))
    print("EAC4_3HOURLY_INTEGRATION_SUCCESS")
    print(
        "targets",
        len(targets),
        "single_level",
        len(single_long),
        "trace_gases",
        len(gas_long),
    )
    print("fused_matrix", len(matrix), "columns", len(matrix.columns))
    print("new_panels", len(new_panels))


if __name__ == "__main__":
    main()
