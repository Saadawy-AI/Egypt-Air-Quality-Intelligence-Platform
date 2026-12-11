"""Run source-specific QA gates and canonical contract adaptation for v4 panels.

No fitting, tuning, cloud calls, or production eligibility is granted here.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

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
PANEL_ROOT = ROOT / "data/processed/ml_multisource_v4"
OUT = ROOT / "data/processed/ml_multisource_v4/phase2_source_gates"
REPORT = ROOT / "docs/reports/ML_MULTI_SOURCE_PHASE2_SOURCE_GATES_2026-12-10.md"
sys.path.insert(0, str(ROOT))
from ml.evaluation.source_vintage_contract import validate_source_vintage_record  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_panel(registry: dict, name: str) -> pd.DataFrame:
    meta = registry["panels"][name]
    path = ROOT / meta["file"]
    if sha256(path) != meta["sha256"]:
        raise RuntimeError(f"Panel checksum mismatch: {name}")
    frame = pd.read_parquet(path)
    if len(frame) != meta["rows"]:
        raise RuntimeError(f"Panel row count mismatch: {name}")
    return frame


def iso_or_none(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        return None
    return stamp.tz_convert("UTC").isoformat().replace("+00:00", "Z")


def station_qa(openaq: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    data = openaq.copy()
    data["valid_time_utc"] = pd.to_datetime(
        data["valid_time_utc"], utc=True, errors="coerce"
    )
    data["value_standardized"] = pd.to_numeric(
        data["value_standardized"], errors="coerce"
    )
    data["coverage_percent"] = pd.to_numeric(data["coverage_percent"], errors="coerce")
    data["station_id"] = data["station_id"].astype(str)
    data["canonical_event"] = data["dedup_status"].eq("canonical_event")
    data["coordinate_valid"] = data["latitude"].between(-90, 90) & data[
        "longitude"
    ].between(-180, 180)
    data["value_valid"] = data["value_standardized"].between(0, 1000)
    data["interval_hourly"] = (
        data["interval"].astype(str).isin(["01:00:00", "0 days 01:00:00", "1:00:00"])
    )
    # A coordinate-axis conflict is known for sensor 2003558 from the independent spatial audit.
    data["known_spatial_conflict"] = data["station_id"].eq("2003558")
    data["candidate_sensor"] = data["station_id"].isin(["17538372", "7041505"])
    data["record_qa_pass"] = (
        data["canonical_event"]
        & data["coordinate_valid"]
        & data["value_valid"]
        & data["interval_hourly"]
        & ~data["known_spatial_conflict"]
    )
    data["training_eligible"] = (
        False  # no data-owner approval / no complete retrieval lineage
    )

    rows = []
    for sensor, group in data.groupby("station_id", dropna=False):
        ordered = group.dropna(subset=["valid_time_utc"]).sort_values("valid_time_utc")
        unique_times = ordered["valid_time_utc"].drop_duplicates().sort_values()
        deltas = unique_times.diff().dropna().dt.total_seconds() / 3600
        span_hours = (
            (unique_times.max() - unique_times.min()).total_seconds() / 3600
            if len(unique_times) > 1
            else 0.0
        )
        expected = span_hours + 1 if span_hours else len(unique_times)
        coverage = len(unique_times) / expected if expected else 0.0
        rows.append(
            {
                "station_id": sensor,
                "rows": int(len(group)),
                "unique_timestamps": int(len(unique_times)),
                "start_utc": iso_or_none(unique_times.min())
                if len(unique_times)
                else None,
                "end_utc": iso_or_none(unique_times.max())
                if len(unique_times)
                else None,
                "max_gap_hours": float(deltas.max()) if len(deltas) else None,
                "median_gap_hours": float(deltas.median()) if len(deltas) else None,
                "observed_hourly_grid_coverage": float(coverage),
                "canonical_rows": int(group["canonical_event"].sum()),
                "record_qa_pass_rows": int(group["record_qa_pass"].sum()),
                "known_spatial_conflict": bool(group["known_spatial_conflict"].any()),
                "candidate_for_manual_review": bool(group["candidate_sensor"].any()),
                "training_eligible_rows": 0,
                "decision": (
                    "EXCLUDE_KNOWN_COORDINATE_AXIS_CONFLICT"
                    if group["known_spatial_conflict"].any()
                    else "MANUAL_SENSOR_QA_AND_DATA_OWNER_APPROVAL_REQUIRED"
                ),
            }
        )
    profile = pd.DataFrame(rows)
    summary = {
        "input_rows": int(len(data)),
        "unique_sensors": int(data["station_id"].nunique()),
        "record_qa_pass_rows": int(data["record_qa_pass"].sum()),
        "canonical_event_rows": int(data["canonical_event"].sum()),
        "known_conflict_rows": int(data["known_spatial_conflict"].sum()),
        "candidate_sensors": sorted(
            data.loc[data["candidate_sensor"], "station_id"].unique().tolist()
        ),
        "training_eligible_rows": 0,
        "spatial_support": "station_point",
        "national_validation_eligible": False,
    }
    return profile, summary


def canonical_gate_summary(station: pd.DataFrame, forecast: pd.DataFrame) -> dict:
    def station_record(row: pd.Series) -> dict:
        return {
            "source_name": row["source_name"],
            "source_product": row["source_product"],
            "source_cohort_id": row["source_cohort_id"],
            "source_record_id": row["source_record_id"],
            "target_semantics": "station_observation",
            "record_role": "label",
            "valid_time_utc": iso_or_none(row["valid_time_utc"]),
            "retrieved_at_utc": iso_or_none(row["retrieved_at_utc"]),
            "unit": row["unit"],
            "quality_status": row["quality_status"],
            "spatial_support_type": "station_point",
            "value": float(row["value_standardized"]),
            "station_id": str(row["station_id"]),
            "pollutant_code": row["pollutant_code"],
            "averaging_period": row["interval"],
            "lineage": {
                "manifest_id": row["manifest_sha256"],
                "raw_sha256": row["source_artifact_sha256"],
                "transformation_version": "openaq_observations_v2",
            },
        }

    def forecast_record(row: pd.Series) -> dict:
        return {
            "source_name": row["source_name"],
            "source_product": row["source_product"],
            "source_cohort_id": row["source_cohort_id"],
            "source_record_id": row["source_record_id"],
            "target_semantics": "forecast_pollutant_output",
            "record_role": "reference",
            "valid_time_utc": iso_or_none(row["valid_time_utc"]),
            "retrieved_at_utc": iso_or_none(row["retrieved_at_utc"]),
            "unit": row["unit"],
            "quality_status": row["quality_status"],
            "spatial_support_type": "governorate_aggregate",
            "value": float(row["value_standardized"]),
            "model_code": row["model_code"],
            "model_run_id": row["model_run_id"],
            "pollutant_code": row["pollutant_code"],
            "forecast_initialization_utc": iso_or_none(
                row["forecast_initialization_utc"]
            ),
            "forecast_lead_hours": int(row["forecast_lead_hours"]),
            "lineage": {
                "manifest_id": row["manifest_sha256"],
                "raw_sha256": row["source_artifact_sha256"],
                "transformation_version": "cams_global_forecast_vintage_v3_panel",
            },
        }

    # Sample across each source family to test the actual adapter mapping; all rows receive
    # separate deterministic structural gates below for missing PIT lineage.
    station_samples = station.sample(min(100, len(station)), random_state=17)
    forecast_samples = forecast.sample(min(100, len(forecast)), random_state=17)

    def validate_sample(records, track):
        valid = 0
        errors = []
        for record in records:
            try:
                validate_source_vintage_record(record, modeling_track=track)
                valid += 1
            except (TypeError, ValueError) as exc:
                errors.extend(part.strip() for part in str(exc).split(";"))
        return valid, pd.Series(errors).value_counts().head(8).to_dict()

    station_records = [station_record(row) for _, row in station_samples.iterrows()]
    forecast_records = [forecast_record(row) for _, row in forecast_samples.iterrows()]
    station_valid, station_errors = validate_sample(
        station_records, "observation_supervised"
    )
    forecast_valid, forecast_errors = validate_sample(
        forecast_records, "forecast_emulation_research"
    )
    return {
        "station_sample_size": len(station_records),
        "station_contract_valid": station_valid,
        "station_contract_invalid": len(station_records) - station_valid,
        "station_common_errors": station_errors,
        "forecast_sample_size": len(forecast_records),
        "forecast_contract_valid": forecast_valid,
        "forecast_contract_invalid": len(forecast_records) - forecast_valid,
        "forecast_common_errors": forecast_errors,
        "decision": "FAIL_CLOSED_UNTIL_RETRIEVAL_AND_RESPONSE_BOUND_AVAILABILITY_LINEAGE_IS_PRESENT",
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    registry = json.loads(
        (PANEL_ROOT / "panel_manifest.json").read_text(encoding="utf-8")
    )
    station = load_panel(registry, "openaq_station_pm25")
    profile, station_summary = station_qa(station)
    profile.to_csv(OUT / "openaq_sensor_qa_profiles.csv", index=False)

    forecast_names = [
        "cams_global_forecast_20261110_20261117_v3_forecast_panel",
        "cams_global_forecast_20261118_20261125_v1_forecast_panel",
    ]
    forecast_parts = [load_panel(registry, name) for name in forecast_names]
    forecast = pd.concat(forecast_parts, ignore_index=True)
    forecast["init_time_utc"] = pd.to_datetime(forecast["init_time_utc"], utc=True)
    forecast["valid_time_utc"] = pd.to_datetime(forecast["valid_time_utc"], utc=True)
    forecast["forecast_initialization_utc"] = pd.to_datetime(
        forecast["forecast_initialization_utc"], utc=True
    )
    forecast["target_valid_time_utc"] = pd.to_datetime(
        forecast["target_valid_time_utc"], utc=True
    )
    forecast["forecast_lead_hours"] = pd.to_numeric(
        forecast["forecast_lead_hours"], errors="raise"
    ).astype(int)
    actual_lead = (
        forecast["valid_time_utc"] - forecast["forecast_initialization_utc"]
    ).dt.total_seconds() / 3600
    if not np.allclose(actual_lead, forecast["forecast_lead_hours"]):
        raise RuntimeError("CAMS forecast lead/time consistency failure")
    if not (forecast["valid_time_utc"] == forecast["target_valid_time_utc"]).all():
        raise RuntimeError("CAMS target/valid time mismatch")
    if forecast.duplicated(["source_cohort_id", "source_record_id"]).any():
        raise RuntimeError("Duplicate forecast source record within cohort")
    forecast["training_eligible"] = False
    forecast["forecast_emulation_only"] = True
    forecast["pit_block_reason"] = (
        "missing_response_bound_model_run_id_and_provider_available_at"
    )
    forecast_path = OUT / "cams_global_forecast_two_cohort_reference_panel.parquet"
    forecast.to_parquet(forecast_path, index=False)

    contract_summary = canonical_gate_summary(station, forecast)
    forecast_summary = {
        "rows": int(len(forecast)),
        "cohorts": sorted(forecast["source_cohort_id"].unique().tolist()),
        "initialization_cycles": int(forecast["init_time_utc"].nunique()),
        "governorates": int(forecast["governorate"].nunique()),
        "leads": sorted(forecast["forecast_lead_hours"].unique().tolist()),
        "pollutants": sorted(forecast["pollutant_code"].unique().tolist()),
        "unique_source_records": int(forecast["source_record_id"].nunique()),
        "model_run_ids_present": int(forecast["model_run_id"].notna().sum()),
        "retrieval_timestamps_present": int(forecast["retrieved_at_utc"].notna().sum()),
        "available_at_present": int(forecast["available_at_utc"].notna().sum()),
        "availability_verified_rows": int(
            forecast["availability_verified"].fillna(False).sum()
        ),
        "training_eligible_rows": 0,
        "sha256": sha256(forecast_path),
    }
    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "RESEARCH_SOURCE_GATES_COMPLETE_TRAINING_BLOCKED",
        "station_qa": station_summary,
        "station_profiles": profile.to_dict(orient="records"),
        "forecast_reference_panel": forecast_summary,
        "canonical_contract_sample": contract_summary,
        "non_actions": [
            "no model training or tuning",
            "no Databricks/Azure/cloud jobs or paid compute",
            "no production registry, ML Gold or inference",
            "no Git commit or push",
        ],
    }
    (OUT / "phase2_source_gate_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )

    report = [
        "# EAQI Multi-Source Phase 2 — Source QA and Canonical Adapter Gates",
        "",
        f"- Generated: {summary['generated_at_utc']}",
        "- Decision: **source adapters and structural checks executed; training remains blocked**.",
        "",
        "## OpenAQ PM2.5 station QA",
        "",
        f"- Input rows: {station_summary['input_rows']:,}; sensors: {station_summary['unique_sensors']}.",
        f"- Record-level structural QA pass: {station_summary['record_qa_pass_rows']:,}.",
        f"- Known coordinate-conflict rows excluded: {station_summary['known_conflict_rows']:,}.",
        "- The two other sensor profiles remain manual-review candidates only; no sensor is approved for supervised training.",
        "- No station is representative of Egypt nationally; PM10 ground labels remain absent.",
        "",
        profile.to_markdown(index=False),
        "",
        "## CAMS Global Forecast reference cohort",
        "",
        f"- Combined reference panel: {forecast_summary['rows']:,} rows; {forecast_summary['initialization_cycles']} issue cycles; {forecast_summary['governorates']} governorates.",
        f"- Leads: {forecast_summary['leads']}; pollutants: {forecast_summary['pollutants']}.",
        f"- Response-bound model run IDs: {forecast_summary['model_run_ids_present']}; retrieval timestamps: {forecast_summary['retrieval_timestamps_present']}; availability timestamps: {forecast_summary['available_at_present']}.",
        "- Both source cohorts remain separately identified in every row. The combined panel is for forecast-emulation research only, not station truth.",
        "",
        "## Canonical contract adapter test",
        "",
        f"- OpenAQ sample: {contract_summary['station_sample_size']} rows; valid {contract_summary['station_contract_valid']}; invalid {contract_summary['station_contract_invalid']}.",
        f"- CAMS forecast sample: {contract_summary['forecast_sample_size']} rows; valid {contract_summary['forecast_contract_valid']}; invalid {contract_summary['forecast_contract_invalid']}.",
        "- Contract errors are retained in JSON; missing retrieval lineage is not fabricated.",
        "",
        "## Release gates",
        "",
        "- OpenAQ: blocked until sensor metadata, coordinate provenance, averaging-period QA, retrieval lineage and data-owner approval are complete.",
        "- CAMS Global Forecast: blocked for operational predictor use until exact response-bound run ID, retrieval/availability time and model-vintage lineage are captured.",
        "- Open-Meteo: blocked until raw response archives preserve units, endpoint/request, provider run metadata bound to that exact response, and provider availability timestamp.",
        "- EAC4: retrospective research track only; no point-in-time operational use.",
        "- No training, tuning, deployment, cloud compute, registry write, Git commit or push.",
        "",
    ]
    REPORT.write_text("\n".join(report), encoding="utf-8")
    print("PHASE2_SOURCE_GATES_COMPLETE")
    print(
        json.dumps(
            {
                "station": station_summary,
                "forecast": forecast_summary,
                "contract": contract_summary,
                "report": str(REPORT),
            },
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
