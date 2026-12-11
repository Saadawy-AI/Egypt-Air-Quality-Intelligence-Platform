from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml.inference.predict_eaqi_five_day_research import (
    _resolve_bundle_path,
    predict_frame,
)

ROOT = Path(__file__).resolve().parents[3]


class FakeRegressor:
    def __init__(self, values):
        self.values = np.asarray(values, dtype=float)

    def predict(self, frame):
        assert len(frame) == len(self.values)
        return self.values


def fake_bundle():
    features = ["feature_a", "feature_b"]
    models = {
        "PM25": FakeRegressor([4.5, -2.0]),
        "PM10": FakeRegressor([12.0, 14.0]),
    }
    bundle = {
        "data_snapshot_id": "b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2",
        "feature_columns": features,
        "models": {
            "PM25": {"selected_candidate": "fake_pm25"},
            "PM10": {"selected_candidate": "fake_pm10"},
        },
    }
    return models, bundle


def test_predicts_pollutants_separately_and_clips_negative_values():
    frame = pd.DataFrame(
        {
            "pollutant": ["PM25", "PM25", "PM10", "PM10"],
            "feature_a": [1.0, 2.0, 3.0, 4.0],
            "feature_b": [5.0, 6.0, 7.0, 8.0],
        }
    )
    result = predict_frame(frame, models_bundle=fake_bundle())

    assert result["prediction_ug_m3"].tolist() == [4.5, 0.0, 12.0, 14.0]
    assert result["prediction_model"].tolist() == [
        "fake_pm25",
        "fake_pm25",
        "fake_pm10",
        "fake_pm10",
    ]
    assert set(result["prediction_unit"]) == {"ug/m3"}
    assert result["prediction_semantics"].str.contains("NOT_GROUND_OBSERVATION").all()


def test_missing_model_feature_is_rejected():
    frame = pd.DataFrame({"pollutant": ["PM25"], "feature_a": [1.0]})
    with pytest.raises(ValueError, match="missing model features"):
        predict_frame(frame, models_bundle=fake_bundle())


def test_non_finite_feature_is_rejected():
    frame = pd.DataFrame(
        {"pollutant": ["PM25"], "feature_a": [np.nan], "feature_b": [1.0]}
    )
    with pytest.raises(ValueError, match="Non-finite model input"):
        predict_frame(frame, models_bundle=fake_bundle())


def test_duplicate_columns_are_rejected():
    frame = pd.DataFrame(
        [["PM25", 1.0, 2.0]], columns=["pollutant", "feature_a", "feature_a"]
    )
    with pytest.raises(ValueError, match="duplicate column names"):
        predict_frame(frame, models_bundle=fake_bundle())


def test_unknown_pollutant_is_rejected():
    frame = pd.DataFrame({"pollutant": ["PM1"], "feature_a": [1.0], "feature_b": [2.0]})
    with pytest.raises(ValueError, match="Unexpected pollutant"):
        predict_frame(frame, models_bundle=fake_bundle())


@pytest.mark.parametrize(
    ("bundle_path", "relative_path"),
    [
        (
            r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform"
            r"\data\staging\research\cohort\manifest.json",
            "06_Lakehouse_Storage/Analytics_Data/staging/research/cohort/manifest.json",
        ),
        (
            r"ml\models\research\five-day\model.joblib",
            "07_Machine_Learning/Models/research/five-day/model.joblib",
        ),
        (
            "data/staging/research/cohort/manifest.json",
            "06_Lakehouse_Storage/Analytics_Data/staging/research/cohort/manifest.json",
        ),
    ],
)
def test_bundle_paths_are_portable_across_windows_and_linux(bundle_path, relative_path):
    resolved = _resolve_bundle_path(bundle_path)
    assert resolved == (ROOT / relative_path).resolve()


def test_bundle_path_cannot_escape_repository_root():
    with pytest.raises(ValueError, match="Windows model bundle path has no repository-relative artifact suffix"):
        _resolve_bundle_path(r"C:\outside\secret.joblib")
