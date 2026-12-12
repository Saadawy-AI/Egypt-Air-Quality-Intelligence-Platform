from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

FEATURE_COLUMNS = [
    "pm25_init_ug_m3",
    "pm10_init_ug_m3",
    "t2m_init_k",
    "d2m_init_k",
    "u10_init_ms",
    "v10_init_ms",
    "sp_init_pa",
    "latitude",
    "longitude",
    "doy_sin",
    "doy_cos",
    "cycle_hour_sin",
    "cycle_hour_cos",
    "governorate",
]
MODEL_FILES = {
    "PM25": "pm25_h48_research.joblib",
    "PM10": "pm10_h48_research.joblib",
}
BUNDLE_FILES = (
    *MODEL_FILES.values(),
    "supervised_governorate_samples.csv",
    "test_metrics.csv",
    "test_predictions.csv",
    "research_model_summary.json",
)
COHORT_ID = "cams_global_forecast_20261110_20261117_v3"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def text_manifest_sha256_matches(path: Path, expected_sha256: str) -> bool:
    """Match a text manifest checksum independently of checkout line endings.

    Source manifests are ordinary Git text files, so Git may check them out as
    LF on Linux and CRLF on Windows. Model bundles can have been created on
    either platform; accept the raw bytes and both normalized newline forms.
    Binary model artifacts continue to use the strict byte-for-byte sha256_file.
    """
    payload = Path(path).read_bytes()
    lf_payload = payload.replace(bytes((13, 10)), bytes((10,))).replace(
        bytes((13,)), bytes((10,))
    )
    crlf_payload = lf_payload.replace(bytes((10,)), bytes((13, 10)))
    expected = str(expected_sha256).strip().lower()
    return expected in {
        hashlib.sha256(payload).hexdigest(),
        hashlib.sha256(lf_payload).hexdigest(),
        hashlib.sha256(crlf_payload).hexdigest(),
    }


def validate_bundle(
    model_dir: Path,
    source_manifest_path: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest_path = model_dir / "MODEL_ARTIFACT_MANIFEST.json"
    summary_path = model_dir / "research_model_summary.json"
    if not manifest_path.is_file() or not summary_path.is_file():
        raise FileNotFoundError("Research model manifest or summary is missing.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if manifest.get("cohort_id") != COHORT_ID or summary.get("cohort_id") != COHORT_ID:
        raise ValueError("Unexpected CAMS research cohort; refusing to load models.")
    if (
        manifest.get("research_only") is not True
        or summary.get("research_only") is not True
    ):
        raise ValueError("Model bundle is not explicitly marked research-only.")
    if manifest.get("operational_forecast_eligible") is not False:
        raise ValueError("Model bundle has an invalid operational eligibility flag.")
    if summary.get("operational_forecast_eligible") is not False:
        raise ValueError("Model summary has an invalid operational eligibility flag.")
    if summary.get("source_manifest_sha256") != manifest.get("source_manifest_sha256"):
        raise ValueError(
            "Source manifest checksum differs between model manifest and summary."
        )

    entries = {
        Path(item["path"].replace("\\", "/")).name: item
        for item in manifest.get("files", [])
        if isinstance(item, dict) and "path" in item
    }
    for filename in BUNDLE_FILES:
        entry = entries.get(filename)
        path = model_dir / filename
        if entry is None or not path.is_file():
            raise FileNotFoundError(
                f"Required research bundle artifact is missing: {filename}"
            )
        if path.stat().st_size != int(entry["bytes"]):
            raise ValueError(f"Research bundle artifact size mismatch: {filename}")
        if sha256_file(path) != entry["sha256"]:
            raise ValueError(f"Research bundle artifact checksum mismatch: {filename}")

    if source_manifest_path is not None:
        if not source_manifest_path.is_file():
            raise FileNotFoundError(
                "Original CAMS forecast source manifest is not mounted."
            )
        if not text_manifest_sha256_matches(
            source_manifest_path, manifest.get("source_manifest_sha256", "")
        ):
            raise ValueError(
                "Original CAMS source manifest SHA-256 does not match the approved model cohort."
            )
    return manifest, summary


def load_research_assets(
    model_dir: Path,
    samples_path: Path,
    source_manifest_path: Path | None = None,
):
    manifest, summary = validate_bundle(model_dir, source_manifest_path)
    if not samples_path.is_file():
        raise FileNotFoundError(
            f"Approved pilot feature samples are missing: {samples_path}"
        )
    samples = pd.read_csv(samples_path)
    required = set(FEATURE_COLUMNS) | {"init_time_utc", "init_date", "init_hour_utc"}
    missing = sorted(required - set(samples.columns))
    if missing:
        raise ValueError(f"Pilot feature samples are missing columns: {missing}")
    if samples.empty:
        raise ValueError("Pilot feature sample file is empty.")

    # The same cycle/governorate features repeat for four pollutant/horizon labels.
    # Verify those repeated feature vectors are identical before reducing to one case.
    key = ["init_time_utc", "governorate"]
    for column in FEATURE_COLUMNS:
        conflicts = samples.groupby(key, dropna=False)[column].nunique(dropna=False)
        if (conflicts > 1).any():
            raise ValueError(
                f"Conflicting feature values found for a cycle/governorate: {column}"
            )
    cases = (
        samples.sort_values(key)
        .drop_duplicates(subset=key, keep="first")
        .reset_index(drop=True)
    )
    if cases.duplicated(subset=key).any():
        raise ValueError("Pilot sample cycle/governorate grain is not unique.")

    models = {
        pollutant: joblib.load(model_dir / filename)
        for pollutant, filename in MODEL_FILES.items()
    }
    metrics = pd.read_csv(model_dir / "test_metrics.csv")
    predictions = pd.read_csv(model_dir / "test_predictions.csv")
    required_prediction_columns = {
        "init_time_utc",
        "governorate",
        "pollutant",
        "horizon_hours",
        "actual_cams_forecast_ug_m3",
        "ml_prediction_ug_m3",
        "persistence_prediction_ug_m3",
    }
    missing_prediction_columns = sorted(
        required_prediction_columns - set(predictions.columns)
    )
    if missing_prediction_columns:
        raise ValueError(
            f"Test predictions are missing columns: {missing_prediction_columns}"
        )
    if (
        predictions.empty
        or predictions.duplicated(
            subset=["init_time_utc", "governorate", "pollutant", "horizon_hours"]
        ).any()
    ):
        raise ValueError(
            "Held-out test predictions are empty or contain duplicate grains."
        )
    return manifest, summary, cases, models, metrics, predictions


def predict_h48(
    models: dict[str, Any], row: pd.Series | dict[str, Any]
) -> dict[str, dict[str, float]]:
    features = pd.DataFrame(
        [{name: row[name] for name in FEATURE_COLUMNS}], columns=FEATURE_COLUMNS
    )
    result: dict[str, dict[str, float]] = {}
    for pollutant, model in models.items():
        prediction = float(np.maximum(model.predict(features)[0], 0.0))
        baseline_column = (
            "pm25_init_ug_m3" if pollutant == "PM25" else "pm10_init_ug_m3"
        )
        result[pollutant] = {
            "persistence_ug_m3": float(row[baseline_column]),
            "research_model_ug_m3": prediction,
        }
    return result
