from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = {
    "governorate_code",
    "governorate_name",
    "forecast_date",
    "PM25_daily_mean_24h_ug_m3",
    "PM10_daily_mean_24h_ug_m3",
    "AQI_24h",
    "AQI_category",
    "dominant_pollutant",
    "AQI_method",
}
EXPECTED_AQI_METHOD = "US_EPA_AQI_2024_PM_BREAKPOINTS"


def sha256_file(path: Path) -> str:
    """Hash forecast text artifacts consistently across Windows and Linux.

    Git normalizes tracked text files to LF in Linux deployments while a
    Windows checkout may expose CRLF. Normalize line endings before hashing
    JSON/CSV files so their SHA-256 sidecars remain portable across platforms.
    """
    path = Path(path)
    payload = path.read_bytes()
    if path.suffix.lower() in {".json", ".csv"}:
        payload = payload.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(payload).hexdigest()


def load_daily_research_forecast(
    csv_path: Path, manifest_path: Path | None = None
) -> tuple[pd.DataFrame, dict]:
    csv_path = Path(csv_path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"Daily research forecast CSV not found: {csv_path}")
    manifest_path = (
        Path(manifest_path)
        if manifest_path
        else csv_path.with_name("run_manifest.json")
    )
    checksum_path = manifest_path.with_name("run_manifest.sha256")
    if not manifest_path.is_file() or not checksum_path.is_file():
        raise FileNotFoundError("Run manifest or SHA-256 sidecar is missing.")

    expected_digest = checksum_path.read_text(encoding="utf-8").strip().split()[0]
    actual_digest = sha256_file(manifest_path)
    if actual_digest.lower() != expected_digest.lower():
        raise ValueError("Run manifest SHA-256 verification failed.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("run_status") != "SUCCESS_RESEARCH_EMULATION_ONLY":
        raise ValueError(
            "Forecast run is not marked as a successful research-only run."
        )
    release_gates = manifest.get("release_gates", {})
    if release_gates.get("production_release_approved") is not False:
        raise ValueError(
            "Research forecast manifest must explicitly block production release."
        )
    if release_gates.get("operational_forecast_eligible") is not False:
        raise ValueError(
            "Research forecast manifest must explicitly block operational use."
        )
    if release_gates.get("official_egypt_aqi") is not False:
        raise ValueError(
            "Research forecast manifest must explicitly disclaim official Egyptian AQI."
        )
    if manifest.get("governorates") != 26 or manifest.get("forecast_days") != 5:
        raise ValueError(
            "Manifest does not describe the expected 26-governorate, five-day product."
        )
    if manifest.get("daily_aqi_rows") != 130:
        raise ValueError("Manifest daily AQI row count is not 130.")

    frame = pd.read_csv(csv_path, dtype={"governorate_code": str})
    missing = REQUIRED_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(f"Daily forecast is missing columns: {sorted(missing)}")
    frame = frame[list(sorted(REQUIRED_COLUMNS))].copy()
    frame["forecast_date"] = pd.to_datetime(
        frame["forecast_date"], errors="raise"
    ).dt.date
    numeric = ["PM25_daily_mean_24h_ug_m3", "PM10_daily_mean_24h_ug_m3", "AQI_24h"]
    for column in numeric:
        frame[column] = pd.to_numeric(frame[column], errors="raise")
        values = frame[column].to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise ValueError(f"{column} contains non-finite values.")
    if (
        (frame[["PM25_daily_mean_24h_ug_m3", "PM10_daily_mean_24h_ug_m3"]] < 0)
        .any()
        .any()
    ):
        raise ValueError("PM concentrations must be non-negative.")
    if ((frame["AQI_24h"] < 0) | (frame["AQI_24h"] > 500)).any():
        raise ValueError("AQI values fall outside the supported 0–500 range.")
    if not np.equal(frame["AQI_24h"], np.floor(frame["AQI_24h"])).all():
        raise ValueError("Daily AQI values must be integer indices.")
    if set(frame["AQI_method"].astype(str)) != {EXPECTED_AQI_METHOD}:
        raise ValueError("Unexpected or mixed AQI methodology.")
    if frame["governorate_name"].astype(str).str.casefold().eq("damietta").any():
        raise ValueError("Damietta must remain excluded from this forecast cohort.")
    if (
        frame["governorate_code"].nunique() != 26
        or frame["governorate_name"].nunique() != 26
    ):
        raise ValueError("Forecast must contain exactly 26 distinct governorates.")
    if frame["forecast_date"].nunique() != 5:
        raise ValueError("Forecast must contain exactly five Cairo-local dates.")
    if (
        len(frame) != 130
        or frame.duplicated(["governorate_code", "forecast_date"]).any()
    ):
        raise ValueError("Expected exactly 130 unique governorate/date rows.")
    expected_dates = pd.date_range(
        manifest["target_date_start_cairo"], manifest["target_date_end_cairo"], freq="D"
    ).date
    if list(sorted(frame["forecast_date"].unique())) != list(expected_dates):
        raise ValueError("CSV date coverage does not match the run manifest.")
    if (
        frame[
            [
                "governorate_code",
                "governorate_name",
                "AQI_category",
                "dominant_pollutant",
            ]
        ]
        .isna()
        .any()
        .any()
    ):
        raise ValueError("Categorical forecast fields contain missing values.")
    return frame.sort_values(["governorate_name", "forecast_date"]).reset_index(
        drop=True
    ), manifest


PERIOD_REQUIRED_COLUMNS = {
    "governorate_code",
    "governorate_name",
    "forecast_date",
    "period",
    "period_code",
    "forecast_origin_utc",
    "forecast_initialization_utc",
    "forecast_valid_time_utc",
    "forecast_lead_hours",
    "forecast_run_id",
    "pollutant",
    "prediction_ug_m3",
    "prediction_model",
    "prediction_unit",
    "prediction_semantics",
    "data_snapshot_id",
    "forecast_batch_id",
    "source_provider",
    "source_provider_availability_verified",
    "operational_forecast_eligible",
}

PERIOD_ORDER = ("morning", "midday", "evening_night")
POLLUTANT_ORDER = ("PM25", "PM10")


def load_period_research_forecast(
    csv_path: Path,
    daily_csv_path: Path | None = None,
    manifest_path: Path | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Load and validate the full 26 x 5 x 3 x 2 period/pollutant research grid."""
    csv_path = Path(csv_path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"Period research forecast CSV not found: {csv_path}")
    period_checksum = csv_path.with_suffix(csv_path.suffix + ".sha256")
    if not period_checksum.is_file():
        raise FileNotFoundError("Period prediction SHA-256 sidecar is missing.")
    expected_period_digest = (
        period_checksum.read_text(encoding="utf-8").strip().split()[0]
    )
    if sha256_file(csv_path).lower() != expected_period_digest.lower():
        raise ValueError("Period prediction SHA-256 verification failed.")
    if daily_csv_path is not None:
        _, manifest = load_daily_research_forecast(daily_csv_path, manifest_path)
    else:
        manifest_file = (
            Path(manifest_path)
            if manifest_path
            else csv_path.with_name("run_manifest.json")
        )
        daily_manifest_csv = csv_path.with_name(
            "current_eaqi_daily_pm25_pm10_aqi_5day_all_governorates.csv"
        )
        if daily_manifest_csv.is_file():
            _, manifest = load_daily_research_forecast(
                daily_manifest_csv, manifest_file
            )
        else:
            checksum = manifest_file.with_name("run_manifest.sha256")
            if not manifest_file.is_file() or not checksum.is_file():
                raise FileNotFoundError("Run manifest or SHA-256 sidecar is missing.")
            expected = checksum.read_text(encoding="utf-8").strip().split()[0]
            if sha256_file(manifest_file).lower() != expected.lower():
                raise ValueError("Run manifest SHA-256 verification failed.")
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            gates = manifest.get("release_gates", {})
            if manifest.get("run_status") != "SUCCESS_RESEARCH_EMULATION_ONLY":
                raise ValueError("Forecast run is not a successful research-only run.")
            if (
                gates.get("production_release_approved") is not False
                or gates.get("operational_forecast_eligible") is not False
            ):
                raise ValueError(
                    "Research forecast must explicitly block production and operational use."
                )
    frame = pd.read_csv(csv_path, dtype={"governorate_code": str})
    missing = PERIOD_REQUIRED_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(f"Period forecast is missing columns: {sorted(missing)}")
    frame = frame.copy()
    frame["forecast_date"] = pd.to_datetime(
        frame["forecast_date"], errors="raise"
    ).dt.date
    frame["prediction_ug_m3"] = pd.to_numeric(frame["prediction_ug_m3"], errors="raise")
    frame["forecast_lead_hours"] = pd.to_numeric(
        frame["forecast_lead_hours"], errors="raise"
    )
    numeric = frame[["prediction_ug_m3", "forecast_lead_hours"]].to_numpy(dtype=float)
    if not np.isfinite(numeric).all():
        raise ValueError("Period predictions or lead hours contain non-finite values.")
    if (frame["prediction_ug_m3"] < 0).any():
        raise ValueError("Period PM concentrations must be non-negative.")
    if set(frame["period"].astype(str)) != set(PERIOD_ORDER):
        raise ValueError(
            "Period forecast must contain morning, midday and evening_night."
        )
    if set(frame["pollutant"].astype(str)) != set(POLLUTANT_ORDER):
        raise ValueError("Period forecast must contain PM25 and PM10.")
    if frame["governorate_name"].astype(str).str.casefold().eq("damietta").any():
        raise ValueError("Damietta must remain excluded from this forecast cohort.")
    if (
        frame["governorate_code"].nunique() != 26
        or frame["governorate_name"].nunique() != 26
    ):
        raise ValueError("Period forecast must contain exactly 26 governorates.")
    if frame["forecast_date"].nunique() != 5:
        raise ValueError("Period forecast must contain exactly five Cairo-local dates.")
    key = ["governorate_code", "forecast_date", "period", "pollutant"]
    if len(frame) != 780 or frame.duplicated(key).any():
        raise ValueError(
            "Expected exactly 780 unique governorate/date/period/pollutant rows."
        )
    if frame["forecast_batch_id"].nunique() != 1:
        raise ValueError("Period predictions contain mixed forecast batches.")
    expected_batch = manifest.get("forecast_batch_id")
    if expected_batch and str(frame["forecast_batch_id"].iloc[0]) != str(
        expected_batch
    ):
        raise ValueError("Period prediction batch ID does not match the run manifest.")
    if (
        not frame["operational_forecast_eligible"]
        .astype(str)
        .str.lower()
        .eq("false")
        .all()
    ):
        raise ValueError("Research period rows must remain operationally ineligible.")
    if (
        not frame["source_provider_availability_verified"]
        .astype(str)
        .str.lower()
        .eq("false")
        .all()
    ):
        raise ValueError(
            "Unverified provider availability must not be represented as verified."
        )
    if set(frame["prediction_semantics"].astype(str)) != {
        "CAMS_EAC4_RESEARCH_EMULATION_NOT_GROUND_OBSERVATION"
    }:
        raise ValueError("Unexpected period prediction target semantics.")
    expected_dates = pd.date_range(
        manifest["target_date_start_cairo"], manifest["target_date_end_cairo"], freq="D"
    ).date
    if list(sorted(frame["forecast_date"].unique())) != list(expected_dates):
        raise ValueError("Period CSV date coverage does not match the run manifest.")
    counts = frame.groupby(["period", "pollutant"]).size()
    if len(counts) != 6 or not (counts == 130).all():
        raise ValueError("Each period/pollutant combination must contain 130 rows.")
    return frame.sort_values(
        ["governorate_name", "forecast_date", "period", "pollutant"]
    ).reset_index(drop=True), manifest
