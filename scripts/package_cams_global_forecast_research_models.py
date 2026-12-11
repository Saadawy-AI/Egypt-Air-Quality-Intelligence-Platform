from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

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
COHORT = "cams_global_forecast_20261110_20261117_v3"
MODEL_DIR = ROOT / "07_Machine_Learning/Models/research/cams_global_forecast" / COHORT
DATA_DIR = (
    ROOT
    / "data/staging/research/cams_global_forecast_vintage_pilot_20261110_20261117_v3"
)
APPROVAL = (
    ROOT
    / "07_Machine_Learning/Training/training_release_approval_cams_global_forecast.json"
)
REPORT = ROOT / "docs/reports/ML_CAMS_GLOBAL_FORECAST_PILOT_MODEL_20261210.md"
PREDICTOR = ROOT / "scripts/predict_cams_global_forecast_research.py"
TRAINER = ROOT / "scripts/train_cams_global_forecast_research_models_v3.py"
BUNDLE = MODEL_DIR / "EAQI_CAMS_Global_Forecast_Research_Model_Bundle_v3.zip"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    summary_path = MODEL_DIR / "research_model_summary.json"
    metrics_path = MODEL_DIR / "test_metrics.csv"
    if not summary_path.is_file() or not metrics_path.is_file():
        raise RuntimeError("Model training artifacts are incomplete")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    metrics = pd.read_csv(metrics_path)
    if summary.get("research_only") is not True:
        raise RuntimeError("Refusing to package non-research model status")
    if summary.get("operational_forecast_eligible") is not False:
        raise RuntimeError("Operational eligibility must remain false")
    if summary.get("governorates") != 26:
        raise RuntimeError("Unexpected spatial coverage; review before packaging")
    if not all(
        bool(row.recommendation_status == "RESEARCH_CANDIDATE")
        for row in metrics[metrics.horizon_hours == 48].itertuples()
    ):
        raise RuntimeError(
            "48-hour candidates did not pass both-metric recommendation gate"
        )

    readme = f"""# EAQI CAMS Global Forecast-vintage Research Model Bundle

## Status

**RESEARCH ONLY. NOT AN OPERATIONAL AIR-QUALITY FORECAST.**

These models emulate the CAMS Global forecast product's own PM outputs. They are not trained against independent ground-monitor observations and must not be described as ground-truth-validated pollution predictions.

## Cohort

- Cohort ID: {COHORT}
- Source: CAMS Global Atmospheric Composition Forecasts (Copernicus Atmosphere Data Store)
- Period: 2026-11-10 through 2026-11-17
- Forecast initialization cycles: 00 UTC and 12 UTC
- Forecast leads used: 0, 24, 48 hours
- Spatial aggregation: CAPMAS 2017 governorate polygons, cosine-latitude-weighted grid-cell means
- Grid: 0.4 degrees, 27 × 33 cells over the selected Egypt-area box
- Spatial coverage: 26/27 governorates; Damietta has no in-polygon grid-cell centre and was excluded. Cairo, Alexandria and Port Said each have one grid centre.
- Supervised rows: {summary["sample_rows"]} across PM2.5/PM10 and 24h/48h targets
- Split per target: 260 train, 52 validation, 104 held-out test rows
- Final test initialization dates: 2026-11-16 and 2026-11-17

## Held-out metrics and decisions

| Target | Selected model | Test MAE (µg/m³) | Test RMSE (µg/m³) | Persistence MAE | Persistence RMSE | Decision |
|---|---|---:|---:|---:|---:|---|
"""
    for row in metrics.itertuples():
        readme += (
            f"| {row.pollutant} +{row.horizon_hours}h | {row.selected_model} | "
            f"{row.mae:.3f} | {row.rmse:.3f} | {row.persistence_mae:.3f} | "
            f"{row.persistence_rmse:.3f} | {row.recommendation_status} |\n"
        )
    readme += """
The +48h PM2.5 ExtraTrees and +48h PM10 CatBoost models beat persistence on both held-out MAE and RMSE and are retained as research candidates. For +24h, persistence is preferred because the selected ML candidates slightly improve MAE but worsen RMSE and R².

## Model files

- pm25_h24_research.joblib
- pm25_h48_research.joblib
- pm10_h24_research.joblib
- pm10_h48_research.joblib

Each file is a fitted pipeline containing one-hot governorate encoding and the selected estimator.

## Inference

The input JSON must contain one object or a list of objects with these exact fields:

- pm25_init_ug_m3, pm10_init_ug_m3
- t2m_init_k, d2m_init_k
- u10_init_ms, v10_init_ms, sp_init_pa
- latitude, longitude
- doy_sin, doy_cos
- cycle_hour_sin, cycle_hour_cos
- governorate

Run from the EAQI repository root:

~~~bash
python scripts/predict_cams_global_forecast_research.py --input path/to/input.json --output path/to/predictions.json
~~~

Predictions are clipped to non-negative values. The output labels +48h as RESEARCH_CANDIDATE and +24h as PERSISTENCE_BASELINE_PREFERRED.

## Reproducibility

- research_model_summary.json contains candidate validation metrics, held-out test metrics, model selection, feature columns, split and approval reference.
- test_metrics.csv, test_predictions.csv, and supervised_governorate_samples.csv preserve evaluation evidence.
- manifest.json and raw ZIP/NetCDF files preserve the ADS request and source checksums.
- forecast_vintage_qualification_audit.json records GRIB metadata, cycle/lead coverage, checksums and spatial support.
- training_release_approval_cams_global_forecast.json binds training authorization to the exact source manifest SHA-256.
- MODEL_ARTIFACT_MANIFEST.json lists SHA-256 checksums for bundle files.

## Limitations and prohibited claims

- CAMS outputs are model products, not independent observations.
- The pilot spans only eight days; the final test spans two days.
- Provider publication/availability timestamps are not verified, so point-in-time eligibility is false.
- Spatial coverage is 26/27 governorates and uneven at 0.4-degree resolution.
- This is not an AQI-index model and does not calculate an AQI category.
- Do not deploy, register, publish to ML Gold, or schedule inference from this pilot.

## Attribution

Source: Copernicus Atmosphere Data Store, CAMS Global Atmospheric Composition Forecasts, dataset cams-global-atmospheric-composition-forecasts, CC-BY-4.0.
"""
    readme_path = MODEL_DIR / "MODEL_BUNDLE_README.md"
    readme_path.write_text(readme, encoding="utf-8")

    sources = [
        *sorted(MODEL_DIR.glob("*_research.joblib")),
        MODEL_DIR / "research_model_summary.json",
        MODEL_DIR / "test_metrics.csv",
        MODEL_DIR / "test_predictions.csv",
        MODEL_DIR / "supervised_governorate_samples.csv",
        MODEL_DIR / "smoke_test_input.json",
        MODEL_DIR / "smoke_test_predictions.json",
        readme_path,
        DATA_DIR / "manifest.json",
        DATA_DIR / "forecast_vintage_qualification_audit.json",
        DATA_DIR / "FORECAST_VINTAGE_QUALIFICATION_AUDIT.md",
        *sorted(DATA_DIR.glob("*.zip")),
        *sorted(DATA_DIR.glob("*.nc")),
        APPROVAL,
        REPORT,
        PREDICTOR,
        TRAINER,
    ]
    missing = [str(path) for path in sources if not path.is_file()]
    if missing:
        raise RuntimeError(f"Missing bundle inputs: {missing}")

    entries = [
        {
            "path": str(path.relative_to(ROOT)),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        }
        for path in sources
    ]
    artifact_manifest = {
        "bundle_schema_version": "1.0",
        "cohort_id": COHORT,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_manifest_sha256": summary["source_manifest_sha256"],
        "research_only": True,
        "operational_forecast_eligible": False,
        "files": entries,
    }
    artifact_manifest_path = MODEL_DIR / "MODEL_ARTIFACT_MANIFEST.json"
    artifact_manifest_path.write_text(
        json.dumps(artifact_manifest, indent=2), encoding="utf-8"
    )

    bundle_files = [*sources, artifact_manifest_path]
    with zipfile.ZipFile(
        BUNDLE, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        for path in bundle_files:
            archive.write(path, arcname=str(path.relative_to(ROOT)))
    print("MODEL_BUNDLE_CREATED")
    print(f"BUNDLE={BUNDLE}")
    print(f"BYTES={BUNDLE.stat().st_size}")
    print(f"SHA256={sha256(BUNDLE)}")
    print(f"FILES={len(bundle_files)}")


if __name__ == "__main__":
    main()
