from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from ml.training import training_gate
from ml.training.training_gate import (
    TrainingReleaseBlocked,
    evaluate_training_release,
    inspect_candidate_manifest,
    require_training_release,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _valid_manifest(path: Path) -> dict:
    data = {
        "status": "TRAINING_APPROVED",
        "training_approved": True,
        "quality_gates_passed": True,
        "data_snapshot_id": "snapshot-test-001",
        "source_cohorts": ["openaq_station_observations"],
        "feature_set_version": "openaq_hourly_v1",
        "feature_columns": ["lag_1", "hour_sin"],
        "target_semantics": "station_observed_measurement",
        "point_in_time_features_verified": True,
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def _valid_approval(path: Path, manifest_path: Path, manifest: dict) -> None:
    approval = {
        "status": "approved",
        "approved_by": "Data Owner",
        "approved_at_utc": "2026-12-09T00:00:00Z",
        "approval_reference": "DECISION-123",
        "approved_tasks": ["openaq_hourly_observation"],
        "dataset_manifest_path": str(manifest_path),
        "dataset_manifest_sha256": _sha(manifest_path),
        "data_snapshot_id": manifest["data_snapshot_id"],
        "source_cohorts": manifest["source_cohorts"],
        "feature_set_version": manifest["feature_set_version"],
        "feature_columns": manifest["feature_columns"],
    }
    path.write_text(json.dumps(approval), encoding="utf-8")


def test_missing_approval_fails_closed(tmp_path):
    result = evaluate_training_release(
        "openaq_hourly_observation", approval_path=tmp_path / "missing.json"
    )
    assert result["status"] == "BLOCKED"
    with pytest.raises(TrainingReleaseBlocked):
        require_training_release("openaq_hourly_observation")


def test_pending_approval_is_not_authorization(tmp_path, monkeypatch):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path = tmp_path / "manifest.json"
    _valid_manifest(manifest_path)
    approval_path = tmp_path / "approval.json"
    _valid_approval(approval_path, manifest_path, json.loads(manifest_path.read_text()))
    approval = json.loads(approval_path.read_text())
    approval["status"] = "pending"
    approval_path.write_text(json.dumps(approval))
    result = evaluate_training_release(
        "openaq_hourly_observation", approval_path=approval_path
    )
    assert result["status"] == "BLOCKED"
    assert any("not exactly 'approved'" in item for item in result["blockers"])


def test_exact_owner_approval_and_manifest_hash_allow_scoped_task(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path = tmp_path / "manifest.json"
    manifest = _valid_manifest(manifest_path)
    approval_path = tmp_path / "approval.json"
    _valid_approval(approval_path, manifest_path, manifest)
    result = evaluate_training_release(
        "openaq_hourly_observation", approval_path=approval_path
    )
    assert result["status"] == "APPROVED"
    assert result["blockers"] == []


def test_manifest_tampering_invalidates_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path = tmp_path / "manifest.json"
    manifest = _valid_manifest(manifest_path)
    approval_path = tmp_path / "approval.json"
    _valid_approval(approval_path, manifest_path, manifest)
    manifest["feature_columns"].append("future_leak")
    manifest_path.write_text(json.dumps(manifest))
    result = evaluate_training_release(
        "openaq_hourly_observation", approval_path=approval_path
    )
    assert result["status"] == "BLOCKED"
    assert any("SHA-256" in item for item in result["blockers"])


def test_reanalysis_dataset_cannot_be_released_for_operational_forecast(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path = tmp_path / "manifest.json"
    manifest = _valid_manifest(manifest_path)
    manifest["target_semantics"] = "modeled_reanalysis_value"
    manifest["forecast_vintage_status"] = "not_qualified"
    manifest["availability_time_utc_verified"] = False
    manifest_path.write_text(json.dumps(manifest))
    approval_path = tmp_path / "approval.json"
    _valid_approval(approval_path, manifest_path, manifest)
    approval = json.loads(approval_path.read_text())
    approval["approved_tasks"] = ["operational_forecast"]
    approval_path.write_text(json.dumps(approval))
    result = evaluate_training_release(
        "operational_forecast", approval_path=approval_path
    )
    assert result["status"] == "BLOCKED"
    assert any("Reanalysis labels" in item for item in result["blockers"])
    assert any("forecast-vintage" in item for item in result["blockers"])


def test_research_only_manifest_is_not_training_ready(tmp_path, monkeypatch):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path = tmp_path / "research.json"
    manifest_path.write_text(
        json.dumps(
            {
                "status": "RESEARCH_ONLY_NOT_TRAINING_APPROVED",
                "source_semantics": "modeled_reanalysis_value_not_ground_observation",
                "limitations": ["Availability time and forecast origin are null."],
                "training_label_candidate_rows": 118314,
            }
        )
    )
    result = inspect_candidate_manifest(manifest_path, task="operational_forecast")
    assert result["status"] == "BLOCKED"
    assert any("research-only" in item.lower() for item in result["blockers"])
    assert any("point-in-time" in item.lower() for item in result["blockers"])


def test_artifact_tampering_invalidates_release_even_when_manifest_hash_is_unchanged(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    artifact_path = tmp_path / "feature_snapshot.parquet"
    artifact_path.write_bytes(b"approved-bytes")
    manifest_path = tmp_path / "manifest.json"
    manifest = _valid_manifest(manifest_path)
    manifest["outputs"] = {
        "parquet": {
            "path": str(artifact_path),
            "sha256": _sha(artifact_path),
        }
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    approval_path = tmp_path / "approval.json"
    _valid_approval(approval_path, manifest_path, manifest)

    artifact_path.write_bytes(b"tampered-bytes")
    result = evaluate_training_release(
        "openaq_hourly_observation", approval_path=approval_path
    )

    assert result["status"] == "BLOCKED"
    assert any("artifact SHA-256 mismatch" in item for item in result["blockers"])


def _valid_noaa_gfs_emulation_manifest(tmp_path: Path) -> tuple[Path, dict]:
    artifact_path = tmp_path / "cohort.parquet"
    artifact_path.write_bytes(b"immutable-research-emulation-cohort")
    manifest = {
        "dataset_name": "NOAA_GFS_to_CAMS_EAC4_seven_day_emulation_v1",
        "status": "TRAINING_APPROVED_RESEARCH_EMULATION",
        "training_approved": True,
        "quality_gates_passed": True,
        "release_decision": "READY_FOR_OWNER_APPROVAL_REVIEW",
        "data_snapshot_id": "gfs-eac4-emulation-snapshot-001",
        "source_cohort": "noaa_gfs_025_forecast_to_cams_eac4_emulation",
        "source_cohorts": ["noaa_gfs_025_forecast", "cams_eac4_reanalysis"],
        "target_semantics": "modeled_reanalysis_value",
        "feature_set_version": "noaa_gfs_025_period_anchor_weather_v1",
        "feature_columns": ["gfs_t2m_c", "gfs_u10_ms", "forecast_lead_hours"],
        "point_in_time_features_verified": False,
        "forecast_vintage_status": "archived_forecast_emulation_not_pit_qualified",
        "availability_time_utc_verified": False,
        "forecast_initialization_verified": True,
        "forecast_lead_verified": True,
        "operational_forecast_eligible": False,
        "outputs": {
            "training_cohort_parquet": {
                "path": str(artifact_path),
                "sha256": _sha(artifact_path),
            }
        },
    }
    manifest_path = tmp_path / "emulation_manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return manifest_path, manifest


def _valid_noaa_gfs_emulation_approval(
    path: Path, manifest_path: Path, manifest: dict
) -> None:
    approval = {
        "status": "approved",
        "approved_by": "Research Data Owner",
        "approved_at_utc": "2026-12-10T16:00:00Z",
        "approval_reference": "EAQI-RESEARCH-EMULATION-DECISION-001",
        "approved_tasks": ["noaa_gfs_eac4_emulation_research"],
        "dataset_manifest_path": str(manifest_path),
        "dataset_manifest_sha256": _sha(manifest_path),
        "data_snapshot_id": manifest["data_snapshot_id"],
        "source_cohorts": manifest["source_cohorts"],
        "feature_set_version": manifest["feature_set_version"],
        "feature_columns": manifest["feature_columns"],
    }
    path.write_text(json.dumps(approval), encoding="utf-8")


def test_noaa_gfs_emulation_preflight_allows_explicit_non_pit_research_semantics(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path, manifest = _valid_noaa_gfs_emulation_manifest(tmp_path)
    manifest["training_approved"] = False
    manifest["status"] = "RESEARCH_COHORT_PENDING_OWNER_APPROVAL"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = inspect_candidate_manifest(
        manifest_path, task="noaa_gfs_eac4_emulation_research"
    )

    assert result["status"] == "BLOCKED"
    assert any("training_approved=true" in item for item in result["blockers"])
    assert not any(
        "Point-in-time feature eligibility" in item for item in result["blockers"]
    )


def test_noaa_gfs_emulation_release_accepts_exact_scoped_research_approval(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path, manifest = _valid_noaa_gfs_emulation_manifest(tmp_path)
    approval_path = tmp_path / "noaa_gfs_approval.json"
    _valid_noaa_gfs_emulation_approval(approval_path, manifest_path, manifest)

    result = evaluate_training_release(
        "noaa_gfs_eac4_emulation_research", approval_path=approval_path
    )

    assert result["status"] == "APPROVED"
    assert result["blockers"] == []


def test_noaa_gfs_emulation_does_not_accept_existing_eac4_approval_task(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path, manifest = _valid_noaa_gfs_emulation_manifest(tmp_path)
    approval_path = tmp_path / "noaa_gfs_approval.json"
    _valid_noaa_gfs_emulation_approval(approval_path, manifest_path, manifest)
    approval = json.loads(approval_path.read_text(encoding="utf-8"))
    approval["approved_tasks"] = ["eac4_reanalysis_research"]
    approval_path.write_text(json.dumps(approval), encoding="utf-8")

    result = evaluate_training_release(
        "noaa_gfs_eac4_emulation_research", approval_path=approval_path
    )

    assert result["status"] == "BLOCKED"
    assert any("not explicitly included" in item for item in result["blockers"])


def test_noaa_gfs_emulation_release_rejects_pit_or_operational_claims(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path, manifest = _valid_noaa_gfs_emulation_manifest(tmp_path)
    manifest["point_in_time_features_verified"] = True
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    approval_path = tmp_path / "noaa_gfs_approval.json"
    _valid_noaa_gfs_emulation_approval(approval_path, manifest_path, manifest)

    result = evaluate_training_release(
        "noaa_gfs_eac4_emulation_research", approval_path=approval_path
    )

    assert result["status"] == "BLOCKED"
    assert any("must not claim point-in-time" in item for item in result["blockers"])


def test_noaa_gfs_emulation_release_rejects_changed_artifact_hash(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(training_gate, "ROOT", tmp_path)
    manifest_path, manifest = _valid_noaa_gfs_emulation_manifest(tmp_path)
    approval_path = tmp_path / "noaa_gfs_approval.json"
    _valid_noaa_gfs_emulation_approval(approval_path, manifest_path, manifest)
    artifact_path = tmp_path / "cohort.parquet"
    artifact_path.write_bytes(b"modified-cohort-bytes")

    result = evaluate_training_release(
        "noaa_gfs_eac4_emulation_research", approval_path=approval_path
    )

    assert result["status"] == "BLOCKED"
    assert any("artifact SHA-256 mismatch" in item for item in result["blockers"])
