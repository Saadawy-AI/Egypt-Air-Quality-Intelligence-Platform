"""Inference API for the five-day EAQI research emulator.

Input rows must already contain NOAA GFS-derived features on the approved
37-column contract. Outputs are CAMS EAC4-emulation concentrations in ug/m3,
not measured air quality or an operational forecast.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PureWindowsPath
from typing import Any

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_ID = "b659c2afe84f39a8c63da7466be706be1de43f1081a694f77eb47838039b2cf2"
DEFAULT_MODEL_DIR = ROOT / "07_Machine_Learning/Models/research/eaqi_five_day_emulation" / SNAPSHOT_ID
POLLUTANTS = ("PM25", "PM10")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_bundle_path(value: str | Path) -> Path:
    """Resolve bundle paths portably while keeping every artifact inside the repo.

    Older model bundles were exported on Windows and contain absolute paths
    such as D:/Projects/.../data/staging/.... Rebase known repository subpaths
    onto this checkout rather than interpreting them as host-specific paths.
    """
    raw = str(value).strip()
    if not raw:
        raise ValueError("Model bundle artifact path must not be empty.")

    normalized = raw.replace("\\", "/")
    lowered = normalized.lower()
    candidate: Path | None = None
    # Rebase paths embedded by the legacy Windows training environment onto
    # the canonical layer-owned paths in this v2 repository.
    path_mappings = (
        (
            "data/staging/",
            ROOT / "06_Lakehouse_Storage/Analytics_Data/staging",
        ),
        ("ml/models/", ROOT / "07_Machine_Learning/Models"),
    )
    for marker, destination_root in path_mappings:
        index = lowered.find(marker)
        if index >= 0:
            suffix = normalized[index + len(marker) :].lstrip("/")
            candidate = destination_root / Path(suffix)
            break

    if candidate is None:
        # PureWindowsPath is required here because Path("C:/...") is relative
        # on Linux, even though it is an absolute Windows drive path.
        if PureWindowsPath(normalized).is_absolute() and not Path(normalized).is_absolute():
            raise ValueError(
                f"Windows model bundle path has no repository-relative artifact suffix: {raw}"
            )
        candidate = Path(normalized)
        if not candidate.is_absolute():
            candidate = ROOT / candidate

    resolved = candidate.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(
            f"Model bundle artifact path resolves outside the repository: {raw}"
        ) from exc
    return resolved


def load_models(
    model_dir: str | Path = DEFAULT_MODEL_DIR,
) -> tuple[dict[str, Any], dict]:
    directory = Path(model_dir).resolve()
    bundle_path = directory / "model_bundle.json"
    if not bundle_path.is_file():
        raise FileNotFoundError(f"Research model bundle not found: {bundle_path}")
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    if bundle.get("data_snapshot_id") != SNAPSHOT_ID:
        raise ValueError("Model bundle references an unexpected dataset snapshot.")
    if bundle.get("status") != "TRAINED_RESEARCH_ONLY_NOT_OPERATIONAL":
        raise ValueError("Model bundle status is not an approved research-only state.")
    manifest_path = _resolve_bundle_path(bundle["dataset_manifest_path"])
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Model dataset manifest is missing: {manifest_path}")
    if sha256_file(manifest_path) != bundle["dataset_manifest_sha256"]:
        raise ValueError("Dataset manifest hash does not match the model bundle.")

    models = {}
    for pollutant in POLLUTANTS:
        spec = bundle["models"].get(pollutant)
        if not spec:
            raise ValueError(f"Model bundle is missing {pollutant}.")
        model_path = _resolve_bundle_path(spec["model_path"])
        metadata_path = _resolve_bundle_path(spec["metadata_path"])
        if not model_path.is_file() or not metadata_path.is_file():
            raise FileNotFoundError(f"Missing model or metadata for {pollutant}.")
        if sha256_file(model_path) != spec["model_sha256"]:
            raise ValueError(f"Model artifact SHA-256 mismatch for {pollutant}.")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("model_sha256") != spec["model_sha256"]:
            raise ValueError(f"Model metadata hash mismatch for {pollutant}.")
        if metadata.get("target_pollutant") != pollutant:
            raise ValueError(f"Model target does not match {pollutant}.")
        if metadata.get("data_snapshot_id") != SNAPSHOT_ID:
            raise ValueError(f"Model snapshot mismatch for {pollutant}.")
        models[pollutant] = joblib.load(model_path)
    return models, bundle


def predict_frame(
    frame: pd.DataFrame,
    *,
    model_dir: str | Path = DEFAULT_MODEL_DIR,
    models_bundle: tuple[dict[str, Any], dict] | None = None,
) -> pd.DataFrame:
    """Predict PM2.5 / PM10 separately for a validated feature batch."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("Input feature batch must be a non-empty pandas DataFrame.")
    if not frame.columns.is_unique:
        raise ValueError(
            "Input contains duplicate column names; provide each feature column once."
        )
    if "pollutant" not in frame.columns:
        raise ValueError("Input must include a pollutant column with PM25 or PM10.")
    models, bundle = (
        models_bundle if models_bundle is not None else load_models(model_dir)
    )
    features = list(bundle["feature_columns"])
    missing = sorted(set(features) - set(frame.columns))
    if missing:
        raise ValueError(f"Input is missing model features: {missing}")
    result = frame.copy()
    result["pollutant"] = result["pollutant"].astype(str).str.upper()
    unexpected = sorted(set(result["pollutant"]) - set(POLLUTANTS))
    if unexpected:
        raise ValueError(f"Unexpected pollutant values: {unexpected}")

    result["prediction_ug_m3"] = np.nan
    result["prediction_model"] = ""
    for pollutant in POLLUTANTS:
        mask = result["pollutant"].eq(pollutant)
        if not mask.any():
            continue
        x = result.loc[mask, features].apply(pd.to_numeric, errors="raise")
        values = x.to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise ValueError(f"Non-finite model input detected for {pollutant}.")
        predictions = np.asarray(models[pollutant].predict(x), dtype=float)
        if not np.isfinite(predictions).all():
            raise ValueError(f"Non-finite model predictions generated for {pollutant}.")
        result.loc[mask, "prediction_ug_m3"] = np.maximum(predictions, 0.0)
        result.loc[mask, "prediction_model"] = bundle["models"][pollutant][
            "selected_candidate"
        ]

    result["prediction_unit"] = "ug/m3"
    result["prediction_semantics"] = (
        "CAMS_EAC4_RESEARCH_EMULATION_NOT_GROUND_OBSERVATION"
    )
    result["data_snapshot_id"] = bundle["data_snapshot_id"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the EAQI five-day research emulator."
    )
    parser.add_argument(
        "--input-csv",
        required=True,
        type=Path,
        help="CSV with pollutant plus the exact 37 model features.",
    )
    parser.add_argument("--output-csv", required=True, type=Path)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    args = parser.parse_args()
    source = pd.read_csv(args.input_csv)
    result = predict_frame(source, model_dir=args.model_dir)
    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output_csv, index=False, encoding="utf-8-sig")
    print(
        json.dumps(
            {
                "status": "SUCCESS_RESEARCH_EMULATION_ONLY",
                "input_rows": len(source),
                "output_rows": len(result),
                "rows_by_pollutant": {
                    key: int(value)
                    for key, value in result.groupby("pollutant").size().items()
                },
                "prediction_min_ug_m3": float(result["prediction_ug_m3"].min()),
                "prediction_max_ug_m3": float(result["prediction_ug_m3"].max()),
                "output_csv": str(args.output_csv.resolve()),
                "operational_forecast_eligible": False,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
