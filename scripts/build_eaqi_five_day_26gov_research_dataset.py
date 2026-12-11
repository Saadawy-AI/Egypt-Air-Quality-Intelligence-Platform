"""Build a five-day, 26-governorate research cohort from the frozen GFS→EAC4 archive.

This is not an operational release: historical provider availability is unverified
and CAMS EAC4 targets are modeled reanalysis, not station observations.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import numpy as np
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.training.training_gate import evaluate_training_release  # noqa: E402

TASK = "noaa_gfs_eac4_emulation_research"
SOURCE_MANIFEST = (
    ROOT / "data/staging/research/noaa_gfs_eac4_emulation_v1/manifest.approved.json"
)
SOURCE_PARQUET = (
    ROOT
    / "data/staging/research/noaa_gfs_eac4_emulation_v1/training_cohort_candidate.parquet"
)
APPROVAL_PATH = (
    ROOT / "07_Machine_Learning/Training/training_release_approval_noaa_gfs_eac4.json"
)
OUTPUT_DIR = (
    ROOT / "data/staging/research/eaqi_five_day_26gov_noaa_gfs_eac4_emulation_v1"
)
TIMEZONE = "Africa/Cairo"
EXCLUDED_CODE = (
    "11"  # Damietta, explicitly excluded from the approved product geography.
)
MAX_LEAD_HOURS = 138
PERIODS = {"morning", "midday", "evening_night"}
POLLUTANTS = {"PM25", "PM10"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    if OUTPUT_DIR.exists():
        raise FileExistsError(
            f"Refusing to overwrite immutable dataset folder: {OUTPUT_DIR}"
        )

    release = evaluate_training_release(TASK, approval_path=APPROVAL_PATH)
    if release.get("status") != "APPROVED":
        raise RuntimeError(
            "Parent research release check failed: "
            + "; ".join(release.get("blockers", []))
        )
    if sha256_file(SOURCE_MANIFEST) != release.get("dataset_manifest_sha256"):
        raise RuntimeError("Source manifest no longer matches its scoped approval.")

    source_manifest = json.loads(SOURCE_MANIFEST.read_text(encoding="utf-8"))
    source_record = source_manifest["outputs"]["training_cohort_parquet"]
    if sha256_file(SOURCE_PARQUET) != source_record["sha256"]:
        raise RuntimeError(
            "Source Parquet hash no longer matches the approved manifest."
        )

    frame = pd.read_parquet(SOURCE_PARQUET)
    required = {
        "governorate_code",
        "governorate_name",
        "forecast_origin_utc",
        "forecast_initialization_utc",
        "forecast_valid_time_utc",
        "forecast_lead_hours",
        "forecast_availability_time_utc",
        "availability_verified",
        "period_start_date",
        "period",
        "pollutant",
        "value",
        "dataset_split",
        "target_source_cohort",
        "feature_source_cohort",
        "target_semantics",
        "training_label_eligible",
        "point_in_time_eligible",
        "operational_forecast_eligible",
        "spatial_coverage_ratio",
        "coverage_ratio",
        "valid_sample_count",
        "expected_sample_count",
        "missing_sample_count",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Missing required source columns: {missing}")

    original_features = list(source_manifest["feature_columns"])
    if "governorate_11" not in original_features:
        raise ValueError("Expected Damietta one-hot source feature is missing.")
    feature_columns = [c for c in original_features if c != "governorate_11"]
    missing_features = sorted(set(feature_columns) - set(frame.columns))
    if missing_features:
        raise ValueError(f"Frozen feature columns missing: {missing_features}")

    governorate_codes = frame["governorate_code"].astype(str).str.zfill(2)
    parent_codes = {str(c).zfill(2) for c in source_manifest["governorate_codes"]}
    in_scope_codes = parent_codes - {EXCLUDED_CODE}
    if len(parent_codes) != 27 or len(in_scope_codes) != 26:
        raise ValueError(
            "Parent geography does not match expected 27→26 governorate scope."
        )

    origins_utc = pd.to_datetime(frame["forecast_origin_utc"], utc=True, errors="raise")
    origin_local_dates = origins_utc.dt.tz_convert(TIMEZONE).dt.date
    target_dates = pd.to_datetime(frame["period_start_date"], errors="raise").dt.date
    day_offsets = pd.Series(
        [
            (target - origin).days
            for origin, target in zip(origin_local_dates, target_dates)
        ],
        index=frame.index,
        dtype="int16",
    )
    leads = pd.to_numeric(frame["forecast_lead_hours"], errors="raise")

    # Exact Cairo date window avoids admitting partial sixth dates for the exceptional 18Z origin.
    mask = (
        governorate_codes.isin(in_scope_codes)
        & day_offsets.between(1, 5)
        & leads.between(1, MAX_LEAD_HOURS)
    )
    selected = frame.loc[mask].copy()
    selected["governorate_code"] = selected["governorate_code"].astype(str).str.zfill(2)
    selected["forecast_origin_local_date"] = origin_local_dates.loc[mask].map(
        lambda value: value.isoformat()
    )
    selected["target_day_offset"] = day_offsets.loc[mask].astype("int8")
    selected = selected.drop(columns=["governorate_11"])
    selected = selected.sort_values(
        [
            "forecast_origin_utc",
            "target_day_offset",
            "period",
            "governorate_code",
            "pollutant",
        ],
        kind="mergesort",
    ).reset_index(drop=True)

    expected_rows_per_origin = 26 * 5 * 3 * 2
    origin_profile = selected.groupby("forecast_origin_utc").agg(
        rows=("value", "size"),
        governorates=("governorate_code", "nunique"),
        dates=("period_start_date", "nunique"),
        periods=("period", "nunique"),
        pollutants=("pollutant", "nunique"),
        split_count=("dataset_split", "nunique"),
    )
    if len(selected) != 104 * expected_rows_per_origin:
        raise ValueError(f"Unexpected row count: {len(selected)}")
    if (
        origin_profile.empty
        or not (origin_profile["rows"] == expected_rows_per_origin).all()
    ):
        raise ValueError(
            "At least one issue cycle lacks a complete 5-day 26-governorate grid."
        )
    if not (origin_profile["governorates"] == 26).all():
        raise ValueError(
            "An issue cycle does not include all 26 in-scope governorates."
        )
    if (
        not (origin_profile["dates"] == 5).all()
        or not (origin_profile["periods"] == 3).all()
    ):
        raise ValueError(
            "An issue cycle does not contain exactly 5 dates and 3 periods."
        )
    if (
        not (origin_profile["pollutants"] == 2).all()
        or not (origin_profile["split_count"] == 1).all()
    ):
        raise ValueError("Pollutant coverage or origin-level split integrity failed.")

    grain = [
        "forecast_origin_utc",
        "period_start_date",
        "period",
        "governorate_code",
        "pollutant",
    ]
    if selected.duplicated(grain).any():
        raise ValueError("Duplicate issue/date/period/governorate/pollutant grain.")
    if set(selected["governorate_code"].unique()) != in_scope_codes:
        raise ValueError(
            "Dataset does not contain exactly the approved 26 governorates."
        )
    if set(selected["period"].unique()) != PERIODS:
        raise ValueError("Unexpected period coverage.")
    if set(selected["pollutant"].unique()) != POLLUTANTS:
        raise ValueError("Both PM2.5 and PM10 must be represented separately.")
    if not selected["training_label_eligible"].fillna(False).astype(bool).all():
        raise ValueError("Selected targets include ineligible label rows.")
    if not selected["target_semantics"].eq("modeled_reanalysis_value").all():
        raise ValueError("Target semantics changed; expected modeled reanalysis.")
    if not selected["target_source_cohort"].eq("cams_eac4_reanalysis").all():
        raise ValueError("Unexpected target source cohort.")
    if not selected["feature_source_cohort"].eq("noaa_gfs_025_forecast").all():
        raise ValueError("Unexpected feature source cohort.")
    values = pd.to_numeric(selected["value"], errors="raise").to_numpy(dtype=float)
    features = selected[feature_columns].to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Target values are null, non-finite, or negative.")
    if not np.isfinite(features).all():
        raise ValueError("Feature matrix contains null or non-finite values.")
    if (pd.to_numeric(selected["spatial_coverage_ratio"]) < 0.995).any():
        raise ValueError("Feature spatial coverage below 99.5%.")
    if (pd.to_numeric(selected["coverage_ratio"]) < 0.995).any():
        raise ValueError("Target temporal coverage below 99.5%.")
    if (pd.to_numeric(selected["missing_sample_count"]) != 0).any():
        raise ValueError("Native target samples are missing.")
    if not (
        pd.to_numeric(selected["valid_sample_count"])
        == pd.to_numeric(selected["expected_sample_count"])
    ).all():
        raise ValueError("Native target sample counts are incomplete.")

    init_utc = pd.to_datetime(
        selected["forecast_initialization_utc"], utc=True, errors="raise"
    )
    valid_utc = pd.to_datetime(
        selected["forecast_valid_time_utc"], utc=True, errors="raise"
    )
    derived_lead = (valid_utc - init_utc).dt.total_seconds() / 3600.0
    declared_lead = pd.to_numeric(selected["forecast_lead_hours"], errors="raise")
    if not np.allclose(derived_lead.to_numpy(), declared_lead.to_numpy(), atol=1e-9):
        raise ValueError(
            "Forecast lead does not equal valid time minus initialization."
        )
    if declared_lead.max() > MAX_LEAD_HOURS:
        raise ValueError("Selected data exceed the five-day product lead cutoff.")

    # Preserve missing availability as missing: do not infer provider publication times.
    availability_null_rows = int(
        selected["forecast_availability_time_utc"].isna().sum()
    )
    availability_verified_rows = int(
        selected["availability_verified"].fillna(False).astype(bool).sum()
    )
    pit_rows = int(selected["point_in_time_eligible"].fillna(False).astype(bool).sum())
    operational_rows = int(
        selected["operational_forecast_eligible"].fillna(False).astype(bool).sum()
    )
    if availability_null_rows != len(selected) or availability_verified_rows != 0:
        raise ValueError(
            "Provider-availability evidence differs from the reviewed parent audit."
        )
    if pit_rows != 0 or operational_rows != 0:
        raise ValueError(
            "Research-only rows are unexpectedly marked PIT/operational eligible."
        )

    split_rows = {
        str(k): int(v) for k, v in selected.groupby("dataset_split").size().items()
    }
    split_origins = {
        str(k): int(v)
        for k, v in selected.groupby("dataset_split")["forecast_origin_utc"]
        .nunique()
        .items()
    }
    expected_split_origins = {"train": 72, "validation": 16, "test": 16}
    if split_origins != expected_split_origins:
        raise ValueError(f"Unexpected chronological split: {split_origins}")

    filter_contract = {
        "version": "eaqi_5day_26gov_research_filter_v1",
        "timezone": TIMEZONE,
        "date_window": "forecast_origin_local_date + 1 through +5 inclusive",
        "maximum_forecast_lead_hours": MAX_LEAD_HOURS,
        "excluded_governorate_code": EXCLUDED_CODE,
        "periods": sorted(PERIODS),
        "pollutants": sorted(POLLUTANTS),
        "expected_rows_per_origin": expected_rows_per_origin,
    }
    source_manifest_sha = sha256_file(SOURCE_MANIFEST)
    source_data_sha = sha256_file(SOURCE_PARQUET)
    snapshot_payload = {
        "source_manifest_sha256": source_manifest_sha,
        "source_data_sha256": source_data_sha,
        "filter_contract": filter_contract,
    }
    snapshot_id = hashlib.sha256(
        json.dumps(snapshot_payload, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=False)
    parquet_path = OUTPUT_DIR / "training_cohort_5day_26gov.parquet"
    selected.to_parquet(parquet_path, index=False, compression="zstd")
    preview_path = OUTPUT_DIR / "training_cohort_preview.csv"
    preview_cols = [
        "forecast_origin_utc",
        "forecast_origin_local_date",
        "target_day_offset",
        "period_start_date",
        "period",
        "governorate_code",
        "governorate_name",
        "pollutant",
        "value",
        "unit",
        "forecast_lead_hours",
        "gfs_t2m_c",
        "gfs_wind_speed_10m_ms",
        "dataset_split",
        "target_semantics",
    ]
    selected[preview_cols].head(200).to_csv(preview_path, index=False, encoding="utf-8")

    profile = {
        "data_snapshot_id": snapshot_id,
        "rows": int(len(selected)),
        "governorates": 26,
        "forecast_origins": int(selected["forecast_origin_utc"].nunique()),
        "rows_by_split": split_rows,
        "origins_by_split": split_origins,
        "rows_by_pollutant": {
            str(k): int(v) for k, v in selected.groupby("pollutant").size().items()
        },
        "rows_by_period": {
            str(k): int(v) for k, v in selected.groupby("period").size().items()
        },
        "rows_by_target_day_offset": {
            str(k): int(v)
            for k, v in selected.groupby("target_day_offset").size().items()
        },
        "forecast_lead_hours_min": float(declared_lead.min()),
        "forecast_lead_hours_max": float(declared_lead.max()),
        "spatial_coverage_min": float(selected["spatial_coverage_ratio"].min()),
        "target_coverage_min": float(selected["coverage_ratio"].min()),
        "availability_null_rows": availability_null_rows,
        "availability_verified_rows": availability_verified_rows,
        "point_in_time_eligible_rows": pit_rows,
        "operationally_eligible_rows": operational_rows,
        "research_quality_checks_passed": True,
        "operational_release_ready": False,
    }
    profile_path = OUTPUT_DIR / "dataset_profile.json"
    write_json(profile_path, profile)

    manifest = {
        "schema_version": "1.0",
        "dataset_name": "EAQI_NOAA_GFS_to_CAMS_EAC4_5day_26governorate_research_v1",
        "status": "RESEARCH_CANDIDATE_NOT_OPERATIONAL_NOT_RELEASED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_snapshot_id": snapshot_id,
        "training_approved": False,
        "quality_gates_passed": True,
        "quality_gate_scope": "research cohort structure/integrity only; no operational PIT qualification",
        "research_quality_checks_passed": True,
        "operational_quality_gates_passed": False,
        "source_cohort": "noaa_gfs_025_forecast_to_cams_eac4_reanalysis_emulation",
        "source_cohorts": ["noaa_gfs_025_forecast", "cams_eac4_reanalysis"],
        "feature_source_cohort": "noaa_gfs_025_forecast",
        "target_source_cohort": "cams_eac4_reanalysis",
        "target_semantics": "modeled_reanalysis_value",
        "feature_set_version": "noaa_gfs_025_period_anchor_weather_26gov_5day_v1",
        "feature_columns": feature_columns,
        "target_columns": ["pollutant", "value"],
        "governorate_codes": sorted(in_scope_codes),
        "governorates": 26,
        "excluded_governorate": {"code": EXCLUDED_CODE, "name": "Damietta"},
        "forecast_horizon": filter_contract,
        "target_periods": {
            "timezone": TIMEZONE,
            "morning": "06:00-12:00 Cairo local",
            "midday": "12:00-18:00 Cairo local",
            "evening_night": "18:00-06:00 next Cairo-local date",
        },
        "pollutants": ["PM25", "PM10"],
        "unit": "ug/m3",
        "row_count": int(len(selected)),
        "forecast_origin_count": int(selected["forecast_origin_utc"].nunique()),
        "rows_by_split": split_rows,
        "origins_by_split": split_origins,
        "rows_by_pollutant": profile["rows_by_pollutant"],
        "rows_by_period": profile["rows_by_period"],
        "forecast_initialization_verified": True,
        "forecast_lead_verified": True,
        "point_in_time_features_verified": False,
        "availability_time_utc_verified": False,
        "forecast_vintage_status": "archived_forecast_emulation_not_pit_qualified",
        "operational_forecast_eligible": False,
        "training_release": {
            "status": "NOT_APPROVED_FOR_DERIVED_SNAPSHOT",
            "parent_approval_status": release["status"],
            "parent_approval_scope": TASK,
            "parent_approval_is_not_inherited": True,
            "required_next_action": "separate owner approval against this exact derived manifest and Parquet hash",
        },
        "parent_source": {
            "manifest_path": SOURCE_MANIFEST.relative_to(ROOT).as_posix(),
            "manifest_sha256": source_manifest_sha,
            "cohort_path": SOURCE_PARQUET.relative_to(ROOT).as_posix(),
            "cohort_sha256": source_data_sha,
            "parent_release_approval_path": APPROVAL_PATH.relative_to(ROOT).as_posix(),
            "parent_release_status": release["status"],
        },
        "availability_evidence": {
            "rows_with_null_forecast_availability_time": availability_null_rows,
            "availability_verified_rows": availability_verified_rows,
            "point_in_time_eligible_rows": pit_rows,
            "operationally_eligible_rows": operational_rows,
        },
        "limitations": [
            "CAMS EAC4 targets are modeled reanalysis values, not ground-station observations.",
            "NOAA GFS forecast initialization and lead are represented, but original provider publication/availability time is not verified.",
            "All selected rows have null forecast availability time; no availability timestamp was inferred or imputed.",
            "This is a research/emulation candidate, not an operationally qualified training dataset.",
            "Historical archive cadence is 104 weekly issue cycles (72 train, 16 validation, 16 test), not daily production history.",
            "No CHMESR/EEAA or OpenAQ station measurements were used as labels.",
            "Damietta is excluded; no outside-polygon spatial substitution was made.",
            "No missing values were filled and no model was trained by this builder.",
        ],
        "outputs": {
            "training_cohort_parquet": {
                "path": parquet_path.relative_to(ROOT).as_posix(),
                "sha256": sha256_file(parquet_path),
                "rows": int(len(selected)),
                "bytes": int(parquet_path.stat().st_size),
            },
            "preview_csv": {
                "path": preview_path.relative_to(ROOT).as_posix(),
                "sha256": sha256_file(preview_path),
                "rows": min(200, int(len(selected))),
                "bytes": int(preview_path.stat().st_size),
            },
            "profile_json": {
                "path": profile_path.relative_to(ROOT).as_posix(),
                "sha256": sha256_file(profile_path),
            },
        },
    }
    manifest_path = OUTPUT_DIR / "manifest.json"
    write_json(manifest_path, manifest)

    readme = f"""# EAQI Five-Day / 26-Governorate Research Candidate

**Status:** Research candidate only; not an operationally approved dataset.

- Rows: {len(selected):,}
- Governorates: 26 (Damietta excluded)
- Forecast origins: {selected["forecast_origin_utc"].nunique()}
- Periods: morning, midday, evening/night
- Targets: PM2.5 and PM10, kept separate
- Horizon: five complete Cairo-local dates after each historical issue date
- Maximum feature lead: {declared_lead.max():.0f} hours
- Snapshot ID: {snapshot_id}

## Files
- training_cohort_5day_26gov.parquet: complete research cohort
- training_cohort_preview.csv: first 200 rows for inspection
- dataset_profile.json: coverage and split profile
- manifest.json: lineage, schema, quality gates and SHA-256 values

## Interpretation and restrictions
Features come from archived NOAA GFS forecasts. Targets are CAMS EAC4 modeled
reanalysis period means, not station observations. Initialization and lead are
represented, but provider publication/availability time is not verified.
All {availability_null_rows:,} selected rows have a null forecast availability
time; zero rows are point-in-time eligible.

The parent approval does not automatically authorize this derived snapshot.
A separate release approval must reference this exact manifest and Parquet hash.
This dataset is not approved for operational training, deployment, public
forecasting, AQI claims or health alerts. No CHMESR/EEAA or OpenAQ observations
were used as labels. No imputation or spatial substitution was performed.
"""
    (OUTPUT_DIR / "README.md").write_text(readme, encoding="utf-8")

    print(
        json.dumps(
            {
                "status": manifest["status"],
                "data_snapshot_id": snapshot_id,
                "row_count": int(len(selected)),
                "governorates": 26,
                "forecast_origins": int(selected["forecast_origin_utc"].nunique()),
                "rows_by_split": split_rows,
                "availability_null_rows": availability_null_rows,
                "point_in_time_eligible_rows": pit_rows,
                "operationally_eligible_rows": operational_rows,
                "parquet_path": manifest["outputs"]["training_cohort_parquet"]["path"],
                "parquet_sha256": manifest["outputs"]["training_cohort_parquet"][
                    "sha256"
                ],
                "manifest_path": manifest_path.relative_to(ROOT).as_posix(),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
