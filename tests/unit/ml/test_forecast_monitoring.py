from __future__ import annotations

import numpy as np

from ml.monitoring.forecast_monitoring import (
    assess_retraining_recommendation,
    evaluate_forecast_performance,
    feature_drift_report,
    population_stability_index,
)


def test_psi_is_stable_for_same_reference_distribution():
    values = np.linspace(1.0, 100.0, 200)
    result = population_stability_index(values, values.copy())

    assert result["status"] == "PASS"
    assert result["psi"] == 0.0
    assert result["severity"] == "STABLE"


def test_psi_flags_large_distribution_shift():
    reference = np.linspace(1.0, 10.0, 200)
    current = np.linspace(30.0, 40.0, 200)
    result = population_stability_index(reference, current)

    assert result["status"] == "PASS"
    assert result["severity"] == "ALERT"
    assert result["psi"] >= 0.2


def test_psi_reports_missingness_without_silent_fill():
    reference = list(np.linspace(1.0, 10.0, 100))
    current = list(np.linspace(1.0, 10.0, 90)) + [None] * 10
    result = population_stability_index(reference, current)

    assert result["current_invalid_rows"] == 10
    assert result["current_missingness_rate"] == 0.1
    assert result["missingness_rate_delta"] == 0.1
    assert result["missingness_severity"] == "ALERT"


def test_feature_drift_marks_missing_feature_as_alert():
    result = feature_drift_report(
        {"temperature": np.linspace(1, 10, 100), "wind": np.linspace(1, 8, 100)},
        {"temperature": np.linspace(1, 10, 100)},
    )

    assert result["alert_count"] == 1
    assert result["features"]["wind"]["status"] == "MISSING_FEATURE"


def test_performance_metrics_preserve_target_semantics_and_compare_baseline():
    actuals = np.arange(30, dtype=float)
    model = actuals + 0.2
    baseline = actuals + 1.0
    result = evaluate_forecast_performance(
        actuals,
        model,
        baseline,
        labels_quality_status="PASS",
        label_semantics="provider_forecast_output",
    )

    assert result["status"] == "PASS"
    assert result["label_semantics"] == "provider_forecast_output"
    assert result["metrics"]["beats_baseline_on_both_metrics"] is True


def test_unqualified_labels_do_not_produce_model_performance_metrics():
    actuals = np.arange(30, dtype=float)
    result = evaluate_forecast_performance(
        actuals,
        actuals,
        actuals + 1,
        labels_quality_status="BLOCKED",
        label_semantics="station_observation_supervised_forecast",
    )

    assert result["status"] == "BLOCKED_LABEL_QUALITY"
    assert result["metrics"] is None


def test_non_finite_rows_block_metrics_to_prevent_misaligned_comparison():
    actuals = [1.0, 2.0, np.nan, 4.0] * 10
    model = [1.0, 2.0, 3.0, 4.0] * 10
    baseline = [1.5, 2.5, 3.5, 4.5] * 10
    result = evaluate_forecast_performance(
        actuals,
        model,
        baseline,
        labels_quality_status="PASS",
        label_semantics="provider_forecast_output",
    )

    assert result["status"] == "BLOCKED_NON_FINITE_ROW_ALIGNMENT"
    assert result["metrics"] is None


def test_retraining_is_only_recommended_for_owner_review_never_executed():
    result = assess_retraining_recommendation(
        {"alert_count": 1},
        {"status": "BLOCKED_LABEL_QUALITY", "rows": 0, "metrics": None},
    )

    assert result["status"] == "OWNER_REVIEW_REQUIRED"
    assert result["retraining_recommended"] is True
    assert result["automatic_retraining_executed"] is False
