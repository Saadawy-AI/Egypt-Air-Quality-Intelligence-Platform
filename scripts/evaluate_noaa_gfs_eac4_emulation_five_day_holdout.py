"""Evaluate the first five local forecast dates from the frozen NOAA→EAC4 test holdout.

This is post-training evaluation only. It does not fit, tune, or modify models.
The holdout slice is consumed by this report and must not be reused for tuning.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

import sys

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
SNAPSHOT_ID = "76e967534c9224ec1f3f71100f165bf480e601ef0b87e501c55a6ce56030681e"
MODEL_DIR = (
    ROOT / "07_Machine_Learning/Models/research/noaa_gfs_eac4_emulation" / SNAPSHOT_ID
)
MAX_FIVE_LOCAL_DAY_LEAD_HOURS = 138
OUTPUT_JSON = (
    ROOT / "docs/reports/NOAA_GFS_EAC4_EMULATION_FIVE_DAY_HOLDOUT_2026-12-10.json"
)
OUTPUT_MD = ROOT / "docs/reports/NOAA_GFS_EAC4_EMULATION_FIVE_DAY_HOLDOUT_2026-12-10.md"
CAIRO = ZoneInfo("Africa/Cairo")


def metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    return {
        "rows": int(len(actual)),
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(mean_squared_error(actual, predicted) ** 0.5),
        "r2": float(r2_score(actual, predicted)),
        "bias": float(np.mean(predicted - actual)),
    }


def compare_predictions(frame: pd.DataFrame) -> dict:
    model = metrics(
        frame["value"].to_numpy(dtype=float),
        frame["prediction"].to_numpy(dtype=float),
    )
    baseline = metrics(
        frame["value"].to_numpy(dtype=float),
        frame["seasonal_baseline_prediction"].to_numpy(dtype=float),
    )
    return {
        "model": model,
        "seasonal_governorate_baseline": baseline,
        "mae_gain_pct_vs_baseline": float(
            (baseline["mae"] - model["mae"]) / baseline["mae"] * 100
        ),
        "rmse_gain_pct_vs_baseline": float(
            (baseline["rmse"] - model["rmse"]) / baseline["rmse"] * 100
        ),
        "both_metrics_gate_passed": (
            model["mae"] < baseline["mae"] and model["rmse"] < baseline["rmse"]
        ),
    }


def main() -> int:
    summary_path = MODEL_DIR / "research_emulation_training_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("data_snapshot_id") != SNAPSHOT_ID:
        raise ValueError("Frozen model summary snapshot ID mismatch.")

    results = {
        "evaluation_name": "NOAA GFS to CAMS EAC4 five-local-day holdout slice",
        "generated_at_cairo": datetime.now(CAIRO).isoformat(),
        "data_snapshot_id": SNAPSHOT_ID,
        "target_semantics": summary.get("target_semantics"),
        "research_only": True,
        "training_or_tuning_performed": False,
        "holdout_slice_consumed": True,
        "maximum_forecast_lead_hours_included": MAX_FIVE_LOCAL_DAY_LEAD_HOURS,
        "selection_rule": (
            "Rows on forecast local days 1..5, derived from period_start_date "
            "minus forecast_origin_utc calendar date, and forecast lead <= 138h. "
            "138h includes the day-five evening/night feature anchor in Cairo standard time."
        ),
        "pollutants": {},
        "limitations": [
            "Targets are CAMS EAC4 modeled-reanalysis values, not station observations.",
            "GFS provider publication/availability at historical issue time remains unverified.",
            "The input cohort uses 16 weekly held-out issue cycles, not daily issue cycles.",
            "The 5-day slice is now evaluated and must not be reused as a tuning set.",
            "A positive RMSE gain alone is insufficient when MAE does not improve under the predeclared both-metrics gate.",
        ],
    }

    for pollutant in ("PM25", "PM10"):
        path = MODEL_DIR / f"{pollutant.lower()}_test_predictions.parquet"
        frame = pd.read_parquet(path)
        required = {
            "forecast_origin_utc",
            "forecast_lead_hours",
            "period_start_date",
            "period",
            "value",
            "prediction",
            "seasonal_baseline_prediction",
        }
        missing = sorted(required - set(frame.columns))
        if missing:
            raise ValueError(f"{pollutant} holdout file missing columns: {missing}")

        origin = pd.to_datetime(frame["forecast_origin_utc"], utc=True, errors="raise")
        period_date = pd.to_datetime(frame["period_start_date"], errors="raise")
        frame = frame.copy()
        frame["forecast_day_offset"] = [
            (period.date() - issue.date()).days
            for period, issue in zip(period_date, origin)
        ]
        frame["forecast_lead_hours"] = pd.to_numeric(
            frame["forecast_lead_hours"], errors="raise"
        )
        sliced = frame.loc[
            frame["forecast_day_offset"].between(1, 5)
            & frame["forecast_lead_hours"].le(MAX_FIVE_LOCAL_DAY_LEAD_HOURS)
        ].copy()
        if sliced.empty:
            raise ValueError(f"No five-day rows found for {pollutant}.")
        day_offsets = sorted(sliced["forecast_day_offset"].unique().tolist())
        periods = sorted(sliced["period"].astype(str).unique().tolist())
        if day_offsets != [1, 2, 3, 4, 5] or len(periods) != 3:
            raise ValueError(
                f"{pollutant} slice does not cover five dates and three periods: "
                f"days={day_offsets}, periods={periods}"
            )

        overall = compare_predictions(sliced)
        by_day = {}
        for day, group in sliced.groupby("forecast_day_offset", sort=True):
            by_day[str(int(day))] = compare_predictions(group)
        by_period = {}
        for period, group in sliced.groupby("period", sort=True):
            by_period[str(period)] = compare_predictions(group)

        results["pollutants"][pollutant] = {
            "rows": int(len(sliced)),
            "weekly_issue_cycles": int(sliced["forecast_origin_utc"].nunique()),
            "dates_per_cycle": int(sliced["period_start_date"].nunique()),
            "periods": periods,
            "forecast_day_offsets": day_offsets,
            "lead_hours_min": float(sliced["forecast_lead_hours"].min()),
            "lead_hours_max": float(sliced["forecast_lead_hours"].max()),
            "overall": overall,
            "by_forecast_day": by_day,
            "by_period": by_period,
        }

    all_passed = all(
        item["overall"]["both_metrics_gate_passed"]
        for item in results["pollutants"].values()
    )
    results["decision"] = (
        "MODEL_PASSES_BOTH_METRICS_GATE_FOR_BOTH_POLLUTANTS"
        if all_passed
        else "SEASONAL_BASELINE_REMAINS_PREFERRED_UNDER_BOTH_METRICS_GATE"
    )

    OUTPUT_JSON.write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    markdown = [
        "# NOAA GFS → CAMS EAC4 — Five-Day Holdout Slice",
        "",
        f"- Generated (Cairo): {results['generated_at_cairo']}",
        f"- Snapshot: {SNAPSHOT_ID}",
        "- Scope: existing untouched test predictions only; no fit, tuning, or API calls.",
        "- Target semantics: CAMS EAC4 modeled reanalysis, not station observations.",
        "- Lead cutoff: 138 hours, including the day-five evening/night feature anchor.",
        "",
        "## Overall metrics",
        "",
        "| Pollutant | Rows | Model MAE | Baseline MAE | Model RMSE | Baseline RMSE | MAE gain % | RMSE gain % | Both-metric gate |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for pollutant, item in results["pollutants"].items():
        model = item["overall"]["model"]
        baseline = item["overall"]["seasonal_governorate_baseline"]
        markdown.append(
            f"| {pollutant} | {item['rows']} | {model['mae']:.3f} | "
            f"{baseline['mae']:.3f} | {model['rmse']:.3f} | "
            f"{baseline['rmse']:.3f} | "
            f"{item['overall']['mae_gain_pct_vs_baseline']:.2f} | "
            f"{item['overall']['rmse_gain_pct_vs_baseline']:.2f} | "
            f"{item['overall']['both_metrics_gate_passed']} |"
        )
    markdown.extend(
        [
            "",
            f"**Decision:** {results['decision']}",
            "",
            "## Interpretation",
            "",
            "The five-day slice is useful research evidence, but it does not clear the predeclared requirement that ML beat the seasonal governorate-period baseline on both MAE and RMSE. The result must not be used to tune these candidates; future candidate comparison needs a new chronological evaluation cohort.",
            "",
            "## Limitations",
            "",
            *[f"- {item}" for item in results["limitations"]],
            "",
            "## Machine-readable report",
            "",
            OUTPUT_JSON.relative_to(ROOT).as_posix(),
            "",
        ]
    )
    OUTPUT_MD.write_text("\n".join(markdown), encoding="utf-8")

    print(
        json.dumps(
            {
                "json_report": OUTPUT_JSON.relative_to(ROOT).as_posix(),
                "markdown_report": OUTPUT_MD.relative_to(ROOT).as_posix(),
                "decision": results["decision"],
                "pollutants": {
                    key: {
                        "rows": value["rows"],
                        "overall": value["overall"],
                    }
                    for key, value in results["pollutants"].items()
                },
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
