from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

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
MODEL_DIR = (
    ROOT
    / "07_Machine_Learning/Models/research/cams_global_forecast/cams_global_forecast_20261110_20261117_v3"
)
FEATURES = [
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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Research-only CAMS forecast-output emulator. Not an operational AQI forecast."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="JSON file containing one object or a list of feature objects",
    )
    parser.add_argument("--output", required=True, help="Output JSON path")
    parser.add_argument("--model-dir", default=str(MODEL_DIR))
    args = parser.parse_args()

    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    rows = payload if isinstance(payload, list) else [payload]
    frame = pd.DataFrame(rows)
    missing = [name for name in FEATURES if name not in frame.columns]
    if missing:
        raise ValueError(f"Missing required input features: {missing}")
    x = frame[FEATURES]
    results = []
    for pollutant in ["pm25", "pm10"]:
        for horizon in [24, 48]:
            model_path = (
                Path(args.model_dir) / f"{pollutant}_h{horizon}_research.joblib"
            )
            if not model_path.is_file():
                raise FileNotFoundError(f"Model artifact missing: {model_path}")
            model = joblib.load(model_path)
            predictions = np.maximum(model.predict(x), 0.0)
            for index, prediction in enumerate(predictions):
                results.append(
                    {
                        "input_row": index,
                        "pollutant": pollutant.upper(),
                        "horizon_hours": horizon,
                        "prediction_ug_m3": float(prediction),
                        "status": "RESEARCH_ONLY_CAMS_FORECAST_OUTPUT_EMULATION",
                        "ground_truth_validated": False,
                        "operational_forecast_eligible": False,
                        "recommendation_status": "RESEARCH_CANDIDATE"
                        if horizon == 48
                        else "PERSISTENCE_BASELINE_PREFERRED",
                    }
                )
    output = {
        "model_cohort": "cams_global_forecast_20261110_20261117_v3",
        "research_only": True,
        "predictions": results,
    }
    Path(args.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"WROTE {len(results)} predictions to {args.output}")


if __name__ == "__main__":
    main()
