from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml.inference.predict_eaqi_five_day_research import (
    DEFAULT_MODEL_DIR,
    load_models,
    predict_frame,
)

INPUT_CSV = DEFAULT_MODEL_DIR / "smoke_test_input_latest_heldout_origin.csv"
REFERENCE_CSV = DEFAULT_MODEL_DIR / "smoke_test_predictions_latest_heldout_origin.csv"


def _is_materialized_file(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        return not path.read_bytes()[:128].startswith(
            b"version https://git-lfs.github.com/spec/v1"
        )
    except OSError:
        return False


_REQUIRED_ARTIFACTS = (
    DEFAULT_MODEL_DIR / "model_bundle.json",
    DEFAULT_MODEL_DIR / "eaqi_pm25_five_day_research.joblib",
    DEFAULT_MODEL_DIR / "eaqi_pm25_five_day_research.json",
    DEFAULT_MODEL_DIR / "eaqi_pm10_five_day_research.joblib",
    DEFAULT_MODEL_DIR / "eaqi_pm10_five_day_research.json",
    INPUT_CSV,
    REFERENCE_CSV,
)


@pytest.mark.skipif(
    not all(_is_materialized_file(path) for path in _REQUIRED_ARTIFACTS),
    reason="Research model Git LFS artifacts are not materialized in this checkout.",
)
def test_real_five_day_models_load_and_reproduce_heldout_smoke_batch():
    # load_models verifies the pinned bundle, dataset manifest, metadata, and model hashes.
    models_bundle = load_models()
    source = pd.read_csv(INPUT_CSV)
    reference = pd.read_csv(REFERENCE_CSV)
    assert len(source) == 780
    assert len(reference) == 780

    result = predict_frame(source, models_bundle=models_bundle)
    assert len(result) == 780
    assert set(result["pollutant"]) == {"PM25", "PM10"}
    assert result.groupby("pollutant").size().to_dict() == {"PM10": 390, "PM25": 390}
    values = result["prediction_ug_m3"].to_numpy(dtype=float)
    assert np.isfinite(values).all()
    assert (values >= 0).all()
    assert result["data_snapshot_id"].eq(
        "b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2"
    ).all()
    assert result["prediction_semantics"].str.contains(
        "NOT_GROUND_OBSERVATION"
    ).all()

    assert "prediction_ug_m3" in reference.columns
    expected = pd.to_numeric(reference["prediction_ug_m3"], errors="raise").to_numpy(
        dtype=float
    )
    assert np.allclose(values, expected, rtol=1e-6, atol=1e-6)
