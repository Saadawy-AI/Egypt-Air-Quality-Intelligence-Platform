"""Filter existing held-out research predictions to the 5-day / 26-gov scope; no fitting."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error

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
SNAPSHOT = "76e967534c9224ec1f3f71100f165bf480e601ef0b87e501c55a6ce56030681e"
MODEL_DIR = (
    ROOT / "07_Machine_Learning/Models/research/noaa_gfs_eac4_emulation" / SNAPSHOT
)
DATASET_DIR = (
    ROOT / "data/staging/research/eaqi_five_day_26gov_noaa_gfs_eac4_emulation_v1"
)
OUTPUT = DATASET_DIR / "existing_model_5day_26gov_test_metrics.json"


def metrics(actual: pd.Series, predicted: pd.Series) -> dict:
    return {
        "rows": int(len(actual)),
        "mae_ug_m3": float(mean_absolute_error(actual, predicted)),
        "rmse_ug_m3": float(mean_squared_error(actual, predicted) ** 0.5),
        "bias_ug_m3": float(np.mean(predicted.to_numpy() - actual.to_numpy())),
    }


def main() -> int:
    if OUTPUT.exists():
        raise FileExistsError(f"Refusing to overwrite {OUTPUT}")
    results = {}
    for pollutant in ("pm25", "pm10"):
        source = MODEL_DIR / f"{pollutant}_test_predictions.parquet"
        data = pd.read_parquet(source)
        codes = data["governorate_code"].astype(str).str.zfill(2)
        issue_date = (
            pd.to_datetime(data["forecast_origin_utc"], utc=True)
            .dt.tz_convert("Africa/Cairo")
            .dt.date
        )
        target_date = pd.to_datetime(data["period_start_date"], errors="raise").dt.date
        day_offset = np.asarray(
            [(target - issue).days for issue, target in zip(issue_date, target_date)]
        )
        lead = pd.to_numeric(data["forecast_lead_hours"], errors="raise")
        mask = (codes != "11") & (day_offset >= 1) & (day_offset <= 5) & (lead <= 138)
        subset = data.loc[mask].copy()
        if len(subset) != 6240 or subset["forecast_origin_utc"].nunique() != 16:
            raise ValueError(
                f"Unexpected held-out five-day 26-governorate coverage for {pollutant}: "
                f"{len(subset)} rows, {subset['forecast_origin_utc'].nunique()} origins"
            )
        results[pollutant.upper()] = {
            "rows": int(len(subset)),
            "forecast_origins": int(subset["forecast_origin_utc"].nunique()),
            "model": metrics(subset["value"], subset["prediction"]),
            "seasonal_governorate_baseline": metrics(
                subset["value"], subset["seasonal_baseline_prediction"]
            ),
            "beats_baseline_on_both_mae_and_rmse": bool(
                mean_absolute_error(subset["value"], subset["prediction"])
                < mean_absolute_error(
                    subset["value"], subset["seasonal_baseline_prediction"]
                )
                and mean_squared_error(subset["value"], subset["prediction"])
                < mean_squared_error(
                    subset["value"], subset["seasonal_baseline_prediction"]
                )
            ),
            "interpretation": (
                "Existing model predictions filtered to this cohort; this script performs "
                "no training, tuning, refit, or threshold selection."
            ),
        }
    payload = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_model_snapshot_id": SNAPSHOT,
        "scope": "26 governorates excluding Damietta; five complete Cairo-local dates; three periods; PM2.5 and PM10",
        "target_semantics": "CAMS EAC4 modeled reanalysis, not station observations",
        "provider_availability_verified": False,
        "operational_forecast_eligible": False,
        "results": results,
    }
    OUTPUT.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
