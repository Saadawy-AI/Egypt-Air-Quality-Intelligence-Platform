from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "09_Consumption" / "Streamlit"))

from research_forecast import (  # noqa: E402
    BUNDLE_FILES,
    COHORT_ID,
    FEATURE_COLUMNS,
    predict_h48,
    text_manifest_sha256_matches,
    validate_bundle,
)


class FakeModel:
    def __init__(self, value: float):
        self.value = value
        self.received_columns = None

    def predict(self, frame: pd.DataFrame):
        self.received_columns = list(frame.columns)
        return [self.value]


def test_text_manifest_checksum_is_portable_across_line_endings(tmp_path: Path):
    lf_manifest = tmp_path / "manifest_lf.json"
    crlf_manifest = tmp_path / "manifest_crlf.json"
    lf_bytes = b'{"cohort": "cams"}' + bytes([10])
    crlf_bytes = lf_bytes.replace(bytes([10]), bytes([13, 10]))
    lf_manifest.write_bytes(lf_bytes)
    crlf_manifest.write_bytes(crlf_bytes)

    windows_checksum = hashlib.sha256(crlf_bytes).hexdigest()
    assert text_manifest_sha256_matches(lf_manifest, windows_checksum)
    assert text_manifest_sha256_matches(crlf_manifest, windows_checksum)
    assert not text_manifest_sha256_matches(lf_manifest, "0" * 64)


def test_predict_h48_uses_exact_training_feature_order_and_persistence():
    row = {name: 1.0 for name in FEATURE_COLUMNS}
    row["governorate"] = "Minya"
    row["pm25_init_ug_m3"] = 12.5
    row["pm10_init_ug_m3"] = 30.0
    pm25 = FakeModel(14.25)
    pm10 = FakeModel(33.75)

    result = predict_h48({"PM25": pm25, "PM10": pm10}, row)

    assert pm25.received_columns == FEATURE_COLUMNS
    assert pm10.received_columns == FEATURE_COLUMNS
    assert result["PM25"] == {
        "persistence_ug_m3": 12.5,
        "research_model_ug_m3": 14.25,
    }
    assert result["PM10"] == {
        "persistence_ug_m3": 30.0,
        "research_model_ug_m3": 33.75,
    }


def test_predict_h48_clips_negative_model_output():
    row = {name: 1.0 for name in FEATURE_COLUMNS}
    row["governorate"] = "Minya"
    models = {"PM25": FakeModel(-4.0), "PM10": FakeModel(-2.0)}

    result = predict_h48(models, row)

    assert result["PM25"]["research_model_ug_m3"] == 0.0
    assert result["PM10"]["research_model_ug_m3"] == 0.0


def test_validate_bundle_rejects_missing_manifest(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        validate_bundle(tmp_path)


def test_validate_bundle_verifies_held_out_prediction_artifact(tmp_path: Path):
    file_entries = []
    for filename in BUNDLE_FILES:
        if filename == "research_model_summary.json":
            continue
        artifact = tmp_path / filename
        artifact.write_bytes(("trusted:" + filename).encode("utf-8"))
        file_entries.append(
            {
                "path": filename,
                "bytes": artifact.stat().st_size,
                "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
            }
        )

    source_digest = "a" * 64
    summary = {
        "cohort_id": COHORT_ID,
        "research_only": True,
        "operational_forecast_eligible": False,
        "source_manifest_sha256": source_digest,
    }
    summary_path = tmp_path / "research_model_summary.json"
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    file_entries.append(
        {
            "path": summary_path.name,
            "bytes": summary_path.stat().st_size,
            "sha256": hashlib.sha256(summary_path.read_bytes()).hexdigest(),
        }
    )
    manifest = {
        "cohort_id": COHORT_ID,
        "research_only": True,
        "operational_forecast_eligible": False,
        "source_manifest_sha256": source_digest,
        "files": file_entries,
    }
    (tmp_path / "MODEL_ARTIFACT_MANIFEST.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    assert "test_predictions.csv" in BUNDLE_FILES
    validate_bundle(tmp_path)

    predictions = tmp_path / "test_predictions.csv"
    predictions.write_bytes(b"x" * predictions.stat().st_size)
    with pytest.raises(
        ValueError,
        match="Research bundle artifact checksum mismatch: test_predictions.csv",
    ):
        validate_bundle(tmp_path)
