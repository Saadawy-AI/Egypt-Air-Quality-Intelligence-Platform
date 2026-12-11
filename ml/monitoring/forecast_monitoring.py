"""Evidence-first monitoring for five-day EAQI forecast candidates.

This module calculates drift/performance evidence only. It never starts training,
publishes forecasts, or converts provider/reanalysis labels into station truth.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import numpy as np


def _finite_values(values: Iterable[object]) -> tuple[np.ndarray, int, int]:
    raw = np.asarray(list(values), dtype=object)
    converted = np.empty(raw.size, dtype=float)
    for index, value in enumerate(raw):
        try:
            converted[index] = float(value)
        except (TypeError, ValueError):
            converted[index] = np.nan
    finite_mask = np.isfinite(converted)
    return converted[finite_mask], int(raw.size - finite_mask.sum()), int(raw.size)


def population_stability_index(
    reference: Iterable[object],
    current: Iterable[object],
    *,
    bins: int = 10,
    epsilon: float = 1e-6,
    minimum_samples: int = 20,
    missingness_warn_delta: float = 0.05,
    missingness_alert_delta: float = 0.10,
) -> dict:
    """Calculate PSI and missingness-rate drift from a reference-only binning."""
    if bins < 2:
        raise ValueError("bins must be at least 2.")
    if not 0 <= missingness_warn_delta < missingness_alert_delta <= 1:
        raise ValueError(
            "Missingness thresholds must satisfy 0 <= warning < alert <= 1."
        )
    ref, ref_invalid, ref_total = _finite_values(reference)
    cur, cur_invalid, cur_total = _finite_values(current)
    if min(len(ref), len(cur)) < minimum_samples:
        return {
            "status": "INSUFFICIENT_DATA",
            "psi": None,
            "reference_valid_rows": int(len(ref)),
            "current_valid_rows": int(len(cur)),
            "reference_invalid_rows": ref_invalid,
            "current_invalid_rows": cur_invalid,
            "reference_missingness_rate": ref_invalid / ref_total
            if ref_total
            else None,
            "current_missingness_rate": cur_invalid / cur_total if cur_total else None,
        }

    edges = np.unique(np.quantile(ref, np.linspace(0.0, 1.0, bins + 1)))
    if len(edges) <= 2:
        pivot = float(edges[0])
        edges = np.asarray([-np.inf, pivot, np.inf], dtype=float)
    else:
        edges[0] = -np.inf
        edges[-1] = np.inf
        edges = np.unique(edges)

    ref_counts = np.histogram(ref, bins=edges)[0].astype(float)
    cur_counts = np.histogram(cur, bins=edges)[0].astype(float)
    ref_share = np.clip(ref_counts / ref_counts.sum(), epsilon, None)
    cur_share = np.clip(cur_counts / cur_counts.sum(), epsilon, None)
    psi = float(np.sum((cur_share - ref_share) * np.log(cur_share / ref_share)))
    reference_missingness = ref_invalid / ref_total if ref_total else 0.0
    current_missingness = cur_invalid / cur_total if cur_total else 0.0
    missingness_delta = abs(current_missingness - reference_missingness)
    psi_severity = "ALERT" if psi >= 0.2 else "WARN" if psi >= 0.1 else "STABLE"
    missingness_severity = (
        "ALERT"
        if missingness_delta >= missingness_alert_delta
        else "WARN"
        if missingness_delta >= missingness_warn_delta
        else "STABLE"
    )
    severity_order = {"STABLE": 0, "WARN": 1, "ALERT": 2}
    severity = max((psi_severity, missingness_severity), key=severity_order.get)
    return {
        "status": "PASS",
        "psi": psi,
        "psi_severity": psi_severity,
        "missingness_rate_delta": missingness_delta,
        "missingness_severity": missingness_severity,
        "severity": severity,
        "reference_valid_rows": int(len(ref)),
        "current_valid_rows": int(len(cur)),
        "reference_invalid_rows": ref_invalid,
        "current_invalid_rows": cur_invalid,
        "reference_missingness_rate": reference_missingness,
        "current_missingness_rate": current_missingness,
    }


def feature_drift_report(
    reference_features: Mapping[str, Iterable[object]],
    current_features: Mapping[str, Iterable[object]],
    *,
    bins: int = 10,
    minimum_samples: int = 20,
) -> dict:
    """Compare shared numeric features; missing columns are explicit blockers."""
    report: dict[str, dict] = {}
    all_features = sorted(set(reference_features) | set(current_features))
    for feature in all_features:
        if feature not in reference_features or feature not in current_features:
            report[feature] = {
                "status": "MISSING_FEATURE",
                "severity": "ALERT",
                "psi": None,
            }
            continue
        report[feature] = population_stability_index(
            reference_features[feature],
            current_features[feature],
            bins=bins,
            minimum_samples=minimum_samples,
        )
    return {
        "feature_count": len(report),
        "alert_count": sum(item.get("severity") == "ALERT" for item in report.values()),
        "warn_count": sum(item.get("severity") == "WARN" for item in report.values()),
        "features": report,
    }


def evaluate_forecast_performance(
    actuals: Iterable[object],
    predictions: Iterable[object],
    baseline_predictions: Iterable[object],
    *,
    labels_quality_status: str,
    label_semantics: str,
    minimum_rows: int = 20,
) -> dict:
    """Evaluate only quality-approved labels and preserve their semantic type."""
    actual, actual_invalid, actual_total = _finite_values(actuals)
    predicted, pred_invalid, _ = _finite_values(predictions)
    baseline, baseline_invalid, _ = _finite_values(baseline_predictions)
    if (
        actual_total != len(predicted) + pred_invalid
        or actual_total != len(baseline) + baseline_invalid
    ):
        raise ValueError(
            "Actual, model, and baseline arrays must have equal row counts."
        )

    result = {
        "label_semantics": label_semantics,
        "labels_quality_status": labels_quality_status,
        "rows": int(len(actual)),
        "excluded_non_finite_rows": actual_invalid,
    }
    if labels_quality_status.upper() != "PASS":
        return {**result, "status": "BLOCKED_LABEL_QUALITY", "metrics": None}
    if not label_semantics:
        return {**result, "status": "BLOCKED_MISSING_LABEL_SEMANTICS", "metrics": None}
    if actual_invalid or pred_invalid or baseline_invalid:
        return {
            **result,
            "status": "BLOCKED_NON_FINITE_ROW_ALIGNMENT",
            "metrics": None,
            "non_finite_counts": {
                "actuals": actual_invalid,
                "predictions": pred_invalid,
                "baseline": baseline_invalid,
            },
        }
    if len(actual) < minimum_rows:
        return {**result, "status": "INSUFFICIENT_DATA", "metrics": None}

    model_error = predicted - actual
    baseline_error = baseline - actual
    model_mae = float(np.mean(np.abs(model_error)))
    baseline_mae = float(np.mean(np.abs(baseline_error)))
    model_rmse = float(np.sqrt(np.mean(np.square(model_error))))
    baseline_rmse = float(np.sqrt(np.mean(np.square(baseline_error))))
    return {
        **result,
        "status": "PASS",
        "metrics": {
            "model_mae": model_mae,
            "model_rmse": model_rmse,
            "model_bias": float(np.mean(model_error)),
            "baseline_mae": baseline_mae,
            "baseline_rmse": baseline_rmse,
            "mae_gain_pct": (
                (baseline_mae - model_mae) / baseline_mae * 100
                if baseline_mae > 0
                else None
            ),
            "rmse_gain_pct": (
                (baseline_rmse - model_rmse) / baseline_rmse * 100
                if baseline_rmse > 0
                else None
            ),
            "beats_baseline_on_both_metrics": (
                model_mae < baseline_mae and model_rmse < baseline_rmse
            ),
        },
    }


def assess_retraining_recommendation(
    drift_report: Mapping[str, object],
    performance_report: Mapping[str, object],
    *,
    minimum_performance_rows: int = 500,
) -> dict:
    """Return a human-review recommendation; never execute a retraining job."""
    alert_count = int(drift_report.get("alert_count", 0) or 0)
    performance = performance_report.get("metrics")
    performance_rows = int(performance_report.get("rows", 0) or 0)
    performance_qualified = (
        performance_report.get("status") == "PASS"
        and isinstance(performance, Mapping)
        and performance_rows >= minimum_performance_rows
    )
    performance_regressed = performance_qualified and not bool(
        performance.get("beats_baseline_on_both_metrics")
    )

    if alert_count or performance_regressed:
        return {
            "status": "OWNER_REVIEW_REQUIRED",
            "retraining_recommended": True,
            "automatic_retraining_executed": False,
            "reason_codes": [
                reason
                for condition, reason in (
                    (alert_count > 0, "feature_drift_alert"),
                    (
                        performance_regressed,
                        "model_did_not_beat_baseline_on_both_metrics",
                    ),
                )
                if condition
            ],
        }
    if not performance_qualified:
        return {
            "status": "INSUFFICIENT_PERFORMANCE_EVIDENCE",
            "retraining_recommended": False,
            "automatic_retraining_executed": False,
            "reason_codes": ["quality_approved_labels_or_minimum_sample_count_missing"],
        }
    return {
        "status": "NO_RETRAINING_SIGNAL",
        "retraining_recommended": False,
        "automatic_retraining_executed": False,
        "reason_codes": [],
    }
