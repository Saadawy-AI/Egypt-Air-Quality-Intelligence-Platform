"""Build a retrospective, research-only EAC4 feature candidate; never trains a model."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import sys

ROOT = Path(__file__).resolve().parents[2]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
RESEARCH = ROOT / "data" / "staging" / "research"
TARGET_DIR = RESEARCH / "cams_eac4_reanalysis_supervised_v1"
AGG_DIR = RESEARCH / "cams_eac4_additional_governorate_aggregation_2024_2025"
OUTPUT = RESEARCH / "cams_eac4_reanalysis_feature_candidates_v1"
TARGET_MANIFEST = TARGET_DIR / "manifest.json"
FEATURE_VARS = ("t2m", "d2m", "u10", "v10", "msl")
PERIOD_ORDER = {"morning": 0, "midday": 1, "evening_night": 2}
PERIOD_START_HOUR = {"morning": 6, "midday": 12, "evening_night": 18}
LAGS = (1, 2, 3)
TZ = ZoneInfo("Africa/Cairo")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _period_start_utc(date_value: str, period: str) -> str:
    local_date = datetime.fromisoformat(str(date_value)).date()
    local = datetime.combine(local_date, time(PERIOD_START_HOUR[period]), tzinfo=TZ)
    return local.astimezone(timezone.utc).isoformat()


def _load_feature_panel() -> tuple[pd.DataFrame, dict]:
    frames = []
    provenance = {}
    for year in (2024, 2025):
        year_dir = AGG_DIR / str(year)
        manifest_path = year_dir / "aggregation_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        parquet_path = year_dir / manifest["groups"]["single"]["period_file"]
        frame = pd.read_parquet(parquet_path)
        required = {
            "year",
            "governorate_code",
            "governorate_name",
            "period_start_date",
            "period",
            "variable",
            "unit",
            "value_mean",
            "sample_count",
            "expected_samples",
            "spatial_coverage_ratio",
            "is_complete",
        }
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"{parquet_path} is missing columns: {sorted(missing)}")
        frame = frame[frame["variable"].isin(FEATURE_VARS)].copy()
        frame["is_complete"] = frame["is_complete"].astype(bool)
        if frame.duplicated(
            ["year", "governorate_code", "period_start_date", "period", "variable"]
        ).any():
            raise ValueError(f"Duplicate feature key in {parquet_path}")
        provenance[str(year)] = {
            "manifest_path": str(manifest_path.relative_to(ROOT)),
            "manifest_sha256": sha256(manifest_path),
            "parquet_path": str(parquet_path.relative_to(ROOT)),
            "parquet_sha256": sha256(parquet_path),
            "rows": int(len(frame)),
            "variables": sorted(frame["variable"].unique().tolist()),
        }
        frames.append(frame)
    raw = pd.concat(frames, ignore_index=True)
    pivot_values = raw.pivot(
        index=[
            "year",
            "governorate_code",
            "governorate_name",
            "period_start_date",
            "period",
        ],
        columns="variable",
        values="value_mean",
    ).reset_index()
    pivot_complete = raw.pivot(
        index=["year", "governorate_code", "period_start_date", "period"],
        columns="variable",
        values="is_complete",
    ).reset_index()
    pivot_complete = pivot_complete.rename(
        columns={v: f"{v}_complete" for v in FEATURE_VARS}
    )
    panel = pivot_values.merge(
        pivot_complete,
        on=["year", "governorate_code", "period_start_date", "period"],
        how="outer",
        validate="one_to_one",
    )
    for variable in FEATURE_VARS:
        if variable not in panel or f"{variable}_complete" not in panel:
            raise ValueError(f"Missing aggregated feature variable: {variable}")
        panel.loc[~panel[f"{variable}_complete"].fillna(False), variable] = np.nan
    panel["period"] = panel["period"].astype(str).str.lower()
    if not set(panel["period"].unique()).issubset(PERIOD_ORDER):
        raise ValueError(
            f"Unexpected period labels: {sorted(panel['period'].unique())}"
        )
    panel["period_order"] = panel["period"].map(PERIOD_ORDER)
    panel["period_start_utc"] = panel.apply(
        lambda row: _period_start_utc(row["period_start_date"], row["period"]), axis=1
    )
    panel = panel.sort_values(["governorate_code", "period_start_utc"]).reset_index(
        drop=True
    )
    panel["period_start_utc"] = pd.to_datetime(panel["period_start_utc"], utc=True)
    return panel, provenance


def build_feature_candidate(
    targets: pd.DataFrame,
    features: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str], dict]:
    keys = [
        "year",
        "governorate_code",
        "governorate_name",
        "period_start_date",
        "period",
    ]
    targets = targets.copy()
    features = features.copy()
    # Canonical crosswalk codes are zero-padded strings; the annual target CSV
    # was read as int64 and loses the leading zero for codes 01–09.
    targets["governorate_code"] = targets["governorate_code"].astype(str).str.zfill(2)
    features["governorate_code"] = features["governorate_code"].astype(str).str.zfill(2)
    if targets.duplicated(keys + ["pollutant"]).any():
        raise ValueError("Duplicate target identity in EAC4 target cohort")
    if features.duplicated(keys).any():
        raise ValueError("Duplicate meteorological feature panel key")
    features = features.sort_values(
        ["governorate_code", "period_start_utc"]
    ).reset_index(drop=True)
    lag_columns = []
    # Lag on the unique governorate-period feature panel BEFORE joining pollutant
    # targets. Otherwise PM25/PM10 duplicate rows would shift against each other.
    for variable in FEATURE_VARS:
        for lag in LAGS:
            col = f"lag{lag}_{variable}"
            features[col] = features.groupby("governorate_code", sort=False)[
                variable
            ].shift(lag)
            lag_columns.append(col)

    available = targets.merge(
        features[keys + ["period_start_utc"] + lag_columns],
        on=keys,
        how="left",
        validate="many_to_one",
    )
    if available["period_start_utc"].isna().any():
        raise ValueError(
            "Some eligible target rows do not match a governorate-period feature row"
        )

    # The contemporaneous reanalysis values are retained for diagnostics only and
    # never included as model features. All candidate numerical covariates are
    # prior-period values; PIT availability is still unproven.
    feature_columns = [
        f"lag{lag}_{variable}" for lag in LAGS for variable in FEATURE_VARS
    ]
    dates = pd.to_datetime(available["period_start_date"], errors="raise")
    day_of_year = dates.dt.dayofyear.to_numpy(dtype=float)
    available["day_of_year_sin"] = np.sin(2 * np.pi * day_of_year / 365.2425)
    available["day_of_year_cos"] = np.cos(2 * np.pi * day_of_year / 365.2425)
    feature_columns += ["day_of_year_sin", "day_of_year_cos"]
    for period in PERIOD_ORDER:
        name = f"period_{period}"
        available[name] = (available["period"] == period).astype("int8")
        feature_columns.append(name)

    governorate_codes = sorted(available["governorate_code"].astype(str).unique())
    for code in governorate_codes:
        name = "governorate_" + "".join(ch for ch in code if ch.isalnum())
        available[name] = (available["governorate_code"].astype(str) == code).astype(
            "int8"
        )
        feature_columns.append(name)

    # Missing lag history is not imputed. No model training is performed here.
    candidate = available.dropna(subset=feature_columns + ["value"]).copy()
    candidate = candidate.sort_values(
        ["period_start_utc", "governorate_code", "pollutant"]
    ).reset_index(drop=True)
    unique_times = pd.Series(
        candidate["period_start_utc"].drop_duplicates().sort_values().unique()
    )
    if len(unique_times) < 10:
        raise ValueError(
            "Not enough distinct period timestamps for chronological splits"
        )
    train_cut = unique_times.iloc[int(len(unique_times) * 0.70)]
    valid_cut = unique_times.iloc[int(len(unique_times) * 0.85)]
    candidate["dataset_split"] = np.select(
        [
            candidate["period_start_utc"] < train_cut,
            candidate["period_start_utc"] < valid_cut,
        ],
        ["train", "validation"],
        default="test",
    )
    candidate["target_record_id"] = (
        candidate["source_record_id"].astype(str)
        + "::"
        + candidate["source_cohort"].astype(str)
    )
    candidate["data_snapshot_semantics"] = "retrospective_reanalysis_feature_candidate"
    candidate["point_in_time_eligible"] = False
    candidate["availability_time_utc"] = pd.NaT
    candidate["forecast_origin_utc"] = pd.NaT
    candidate["feature_set_version"] = "eac4_reanalysis_lagged_meteorology_v1"
    candidate["target_semantics"] = "modeled_reanalysis_value"
    candidate["feature_source_cohort"] = "cams_eac4_reanalysis"
    candidate["feature_availability_status"] = "historical_issue_time_not_proven"

    required = (
        keys
        + [
            "pollutant",
            "value",
            "unit",
            "source_cohort",
            "target_semantics",
            "source_dataset_version",
            "source_record_id",
            "valid_sample_count",
            "expected_sample_count",
            "coverage_ratio",
            "quality_status",
            "period_start_utc",
            "target_record_id",
            "data_snapshot_semantics",
            "point_in_time_eligible",
            "availability_time_utc",
            "forecast_origin_utc",
            "feature_set_version",
            "feature_source_cohort",
            "feature_availability_status",
            "dataset_split",
        ]
        + feature_columns
    )
    result = candidate[required].copy()
    summary = {
        "target_rows_before_features": int(len(targets)),
        "rows_after_lag_and_feature_completeness": int(len(result)),
        "excluded_missing_lag_history_or_features": int(len(targets) - len(result)),
        "rows_by_pollutant": {
            str(k): int(v) for k, v in result.groupby("pollutant").size().items()
        },
        "rows_by_split": {
            str(k): int(v) for k, v in result.groupby("dataset_split").size().items()
        },
        "governorates": int(result["governorate_code"].nunique()),
        "years": sorted(result["year"].astype(int).unique().tolist()),
        "features": feature_columns,
        "all_feature_values_finite": bool(
            np.isfinite(result[feature_columns].to_numpy(dtype=float)).all()
        ),
        "no_contemporaneous_raw_eac4_predictors": True,
        "point_in_time_eligible": False,
    }
    return result, feature_columns, summary


def main() -> int:
    target_manifest = json.loads(TARGET_MANIFEST.read_text(encoding="utf-8"))
    targets_path = TARGET_DIR / target_manifest["outputs"]["training_label_candidates"]
    targets = pd.read_parquet(targets_path)
    features, feature_provenance = _load_feature_panel()
    candidate, feature_columns, summary = build_feature_candidate(targets, features)

    input_hashes = {
        "target_manifest": sha256(TARGET_MANIFEST),
        "target_candidates": sha256(targets_path),
    }
    for year, item in feature_provenance.items():
        input_hashes[f"features_{year}_manifest"] = item["manifest_sha256"]
        input_hashes[f"features_{year}_parquet"] = item["parquet_sha256"]
    identity_bytes = json.dumps(
        {
            "inputs": input_hashes,
            "features": feature_columns,
            "version": "eac4_reanalysis_lagged_meteorology_v1",
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    snapshot_id = hashlib.sha256(identity_bytes).hexdigest()

    OUTPUT.mkdir(parents=True, exist_ok=True)
    parquet_path = OUTPUT / "research_feature_candidates.parquet"
    csv_path = OUTPUT / "research_feature_candidates.csv"
    candidate.to_parquet(parquet_path, index=False)
    candidate.to_csv(csv_path, index=False)
    manifest = {
        "dataset_name": "CAMS_EAC4_reanalysis_lagged_meteorology_feature_candidate_v1",
        "status": "RESEARCH_FEATURE_CANDIDATE_NOT_TRAINING_APPROVED",
        "training_approved": False,
        "quality_gates_passed": True,
        "data_snapshot_id": snapshot_id,
        "source_cohort": "cams_eac4_reanalysis",
        "source_cohorts": ["cams_eac4_reanalysis"],
        "target_semantics": "modeled_reanalysis_value",
        "feature_set_version": "eac4_reanalysis_lagged_meteorology_v1",
        "feature_columns": feature_columns,
        "feature_count": len(feature_columns),
        "point_in_time_features_verified": False,
        "forecast_vintage_status": "not_qualified",
        "availability_time_utc_verified": False,
        "availability_time_utc": None,
        "forecast_origin_utc": None,
        "availability_semantics": "not_proven_for_historical_reanalysis_issue_times",
        "spatial_scope": "CAPMAS_admin1_27_governorates",
        "temporal_scope": "2024-01-01_to_2025-12-31_Africa_Cairo",
        "row_summary": summary,
        "feature_sources": feature_provenance,
        "input_sha256": input_hashes,
        "outputs": {
            "parquet": {
                "path": str(parquet_path.relative_to(ROOT)),
                "rows": int(len(candidate)),
                "sha256": sha256(parquet_path),
                "bytes": int(parquet_path.stat().st_size),
            },
            "csv": {
                "path": str(csv_path.relative_to(ROOT)),
                "rows": int(len(candidate)),
                "sha256": sha256(csv_path),
                "bytes": int(csv_path.stat().st_size),
            },
        },
        "limitations": [
            "CAMS EAC4 is modeled atmospheric reanalysis, not ground-monitor truth or operational forecast.",
            "Lagged predictors are prior valid-time periods, but their historical issue-time availability is not proven.",
            "This is a retrospective research feature candidate, not a point-in-time operational dataset.",
            "No OpenAQ station observations are mixed into this target cohort.",
            "PM25 and PM10 remain separate targets and must be evaluated separately.",
            "The 54 incomplete year-end period targets remain excluded before feature alignment.",
            "No model training, evaluation, model registration, Gold publication, or production inference was run.",
            "No source-owner or data-owner training approval is implied.",
        ],
        "release_decision": "BLOCKED_UNTIL_EXPLICIT_RESEARCH_TRAINING_APPROVAL",
        "operational_forecast_eligible": False,
    }
    manifest_path = OUTPUT / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "manifest": str(manifest_path.relative_to(ROOT)),
                "status": manifest["status"],
                "data_snapshot_id": snapshot_id,
                "summary": summary,
                "quality_gates_passed": True,
                "training_approved": False,
                "operational_forecast_eligible": False,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
