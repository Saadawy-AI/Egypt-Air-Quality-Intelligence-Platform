import pytest

from ml.inference.model_contract import ModelContractError, validate_model_contract


class _FakeModel:
    def __init__(self, n_features, names=None):
        self.n_features_in_ = n_features
        if names is not None:
            self.feature_names_in_ = names


FEATURES = ["lag_1", "lag_2", "hour_sin"]


def _approved_metadata():
    return {
        "feature_columns": FEATURES.copy(),
        "production_deployed": True,
        "candidate_status": "approved_for_production",
        "evaluation": {"candidate_gate_passed": True},
    }


def test_accepts_matching_approved_artifact():
    validate_model_contract(_FakeModel(3, FEATURES), _approved_metadata(), FEATURES)


def test_rejects_stale_feature_metadata_order_or_names():
    metadata = _approved_metadata()
    metadata["feature_columns"] = ["lag_2", "lag_1", "hour_sin"]
    with pytest.raises(ModelContractError, match="Feature contract mismatch"):
        validate_model_contract(_FakeModel(3), metadata, FEATURES)


def test_rejects_model_dimension_mismatch():
    with pytest.raises(ModelContractError, match="expects 4 features"):
        validate_model_contract(_FakeModel(4), _approved_metadata(), FEATURES)


def test_rejects_fitted_feature_name_mismatch():
    with pytest.raises(ModelContractError, match="feature_names_in_"):
        validate_model_contract(
            _FakeModel(3, ["lag_1", "hour_sin", "lag_2"]),
            _approved_metadata(),
            FEATURES,
        )


def test_rejects_candidate_not_explicitly_approved_for_production():
    metadata = _approved_metadata()
    metadata["production_deployed"] = False
    with pytest.raises(ModelContractError, match="does not explicitly approve"):
        validate_model_contract(_FakeModel(3), metadata, FEATURES)


def test_rejects_candidate_gate_failure():
    metadata = _approved_metadata()
    metadata["evaluation"]["candidate_gate_passed"] = False
    with pytest.raises(ModelContractError, match="gate has not explicitly passed"):
        validate_model_contract(_FakeModel(3), metadata, FEATURES)
