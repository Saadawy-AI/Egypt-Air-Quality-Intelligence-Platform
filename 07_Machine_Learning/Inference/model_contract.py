"""Fail-closed model artifact contract checks; this module never enables deployment."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


class ModelContractError(ValueError):
    """Raised when a serialized model cannot safely satisfy its declared contract."""


def validate_model_contract(
    model: Any,
    metadata: dict,
    expected_features: Sequence[str],
    *,
    require_production_approval: bool = True,
) -> None:
    """Validate estimator dimensions, feature order, and deployment approval.

    This is intentionally fail-closed: a candidate model is not made callable
    merely because its pickle/joblib file can be loaded.
    """
    expected = list(expected_features)
    declared = metadata.get("feature_columns")
    if not isinstance(declared, list):
        raise ModelContractError("Metadata must declare feature_columns as a list.")
    if declared != expected:
        raise ModelContractError(
            "Feature contract mismatch: metadata feature_columns do not exactly "
            "match the current inference feature order."
        )

    feature_count = getattr(model, "n_features_in_", None)
    if feature_count is None:
        raise ModelContractError("Model artifact does not expose n_features_in_.")
    if int(feature_count) != len(expected):
        raise ModelContractError(
            f"Model expects {feature_count} features but current contract provides "
            f"{len(expected)}."
        )

    fitted_names = getattr(model, "feature_names_in_", None)
    if fitted_names is not None and list(fitted_names) != expected:
        raise ModelContractError(
            "Fitted model feature_names_in_ do not match the current feature order."
        )

    if require_production_approval:
        if metadata.get("production_deployed") is not True:
            raise ModelContractError(
                "Model metadata does not explicitly approve production."
            )
        if metadata.get("candidate_status") != "approved_for_production":
            raise ModelContractError("Candidate status is not approved_for_production.")
        evaluation = metadata.get("evaluation")
        if (
            not isinstance(evaluation, dict)
            or evaluation.get("candidate_gate_passed") is not True
        ):
            raise ModelContractError("Model evaluation gate has not explicitly passed.")
