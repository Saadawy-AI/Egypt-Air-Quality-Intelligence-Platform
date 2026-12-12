from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "09_Consumption" / "Streamlit"))

from research_daily_forecast import (  # noqa: E402
    load_daily_research_forecast,
    load_period_research_forecast,
    sha256_file,
)


def make_bundle(tmp_path: Path) -> Path:
    rows = []
    for code in range(1, 27):
        name = f"Governorate {code}"
        for day in pd.date_range("2026-12-11", periods=5, freq="D"):
            rows.append(
                {
                    "governorate_code": f"{code:02d}",
                    "governorate_name": name,
                    "forecast_date": day.date().isoformat(),
                    "PM25_daily_mean_24h_ug_m3": 12.5,
                    "PM10_daily_mean_24h_ug_m3": 20.5,
                    "AQI_24h": 55,
                    "AQI_category": "Moderate",
                    "dominant_pollutant": "PM25",
                    "AQI_method": "US_EPA_AQI_2024_PM_BREAKPOINTS",
                }
            )
    csv_path = tmp_path / "daily.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    manifest = {
        "run_status": "SUCCESS_RESEARCH_EMULATION_ONLY",
        "release_gates": {
            "production_release_approved": False,
            "operational_forecast_eligible": False,
            "official_egypt_aqi": False,
        },
        "governorates": 26,
        "forecast_days": 5,
        "daily_aqi_rows": 130,
        "prediction_rows": 780,
        "forecast_batch_id": "test-batch",
        "target_date_start_cairo": "2026-12-11",
        "target_date_end_cairo": "2026-12-15",
    }
    manifest_path = tmp_path / "run_manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    digest = sha256_file(manifest_path)
    manifest_path.with_name("run_manifest.sha256").write_text(digest, encoding="utf-8")
    period_rows = []
    for code in range(1, 27):
        for day in pd.date_range("2026-12-11", periods=5, freq="D"):
            for period in ("morning", "midday", "evening_night"):
                for pollutant in ("PM25", "PM10"):
                    period_rows.append(
                        {
                            "governorate_code": f"{code:02d}",
                            "governorate_name": f"Governorate {code}",
                            "forecast_date": day.date().isoformat(),
                            "period": period,
                            "period_code": period.upper(),
                            "forecast_origin_utc": "2026-12-10T00:00:00Z",
                            "forecast_initialization_utc": "2026-12-10T00:00:00Z",
                            "forecast_valid_time_utc": "2026-12-11T06:00:00Z",
                            "forecast_lead_hours": 30,
                            "forecast_run_id": "20261210T0000Z",
                            "pollutant": pollutant,
                            "prediction_ug_m3": 12.0 if pollutant == "PM25" else 20.0,
                            "prediction_model": "catboost",
                            "prediction_unit": "ug/m3",
                            "prediction_semantics": "CAMS_EAC4_RESEARCH_EMULATION_NOT_GROUND_OBSERVATION",
                            "data_snapshot_id": "snapshot-test",
                            "forecast_batch_id": "test-batch",
                            "source_provider": "NOAA/NCEP GFS",
                            "source_provider_availability_verified": False,
                            "operational_forecast_eligible": False,
                        }
                    )
    period_path = tmp_path / "current_eaqi_period_pm25_pm10_5day_predictions.csv"
    pd.DataFrame(period_rows).to_csv(period_path, index=False)
    period_digest = sha256_file(period_path)
    period_path.with_suffix(period_path.suffix + ".sha256").write_text(
        f"{period_digest}  {period_path.name}\\n", encoding="ascii"
    )
    return csv_path


def test_sha256_is_stable_across_text_line_endings(tmp_path: Path):
    lf_path = tmp_path / "manifest_lf.json"
    crlf_path = tmp_path / "manifest_crlf.json"
    payload = b'{"first": 1}' + bytes([10]) + b'{"second": 2}' + bytes([10])
    lf_path.write_bytes(payload)
    crlf_path.write_bytes(payload.replace(bytes([10]), bytes([13, 10])))

    expected = hashlib.sha256(payload).hexdigest()
    assert sha256_file(lf_path) == expected
    assert sha256_file(crlf_path) == expected


def test_loads_forecast_bundle_after_linux_lf_checkout(tmp_path: Path):
    daily_path = make_bundle(tmp_path)
    manifest_path = daily_path.with_name("run_manifest.json")
    period_path = daily_path.with_name(
        "current_eaqi_period_pm25_pm10_5day_predictions.csv"
    )

    for path in (daily_path, manifest_path, period_path):
        payload = path.read_bytes()
        path.write_bytes(
            payload.replace(bytes([13, 10]), bytes([10])).replace(
                bytes([13]), bytes([10])
            )
        )

    daily, _ = load_daily_research_forecast(daily_path)
    periods, _ = load_period_research_forecast(period_path, daily_path)
    assert len(daily) == 130
    assert len(periods) == 780


def test_loads_complete_26_governorate_five_day_product(tmp_path: Path):
    frame, manifest = load_daily_research_forecast(make_bundle(tmp_path))
    assert len(frame) == 130
    assert frame["governorate_name"].nunique() == 26
    assert frame["forecast_date"].nunique() == 5
    assert manifest["run_status"] == "SUCCESS_RESEARCH_EMULATION_ONLY"


def test_rejects_missing_governorate_day_row(tmp_path: Path):
    path = make_bundle(tmp_path)
    frame = pd.read_csv(path)
    frame.iloc[:-1].to_csv(path, index=False)
    with pytest.raises(ValueError, match="130 unique"):
        load_daily_research_forecast(path)


def test_rejects_damietta(tmp_path: Path):
    path = make_bundle(tmp_path)
    frame = pd.read_csv(path)
    frame.loc[0, "governorate_name"] = "Damietta"
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="Damietta"):
        load_daily_research_forecast(path)


def test_rejects_modified_manifest(tmp_path: Path):
    path = make_bundle(tmp_path)
    manifest = path.with_name("run_manifest.json")
    manifest.write_text(manifest.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        load_daily_research_forecast(path)


def test_rejects_non_finite_pollutant(tmp_path: Path):
    path = make_bundle(tmp_path)
    frame = pd.read_csv(path)
    frame.loc[0, "PM25_daily_mean_24h_ug_m3"] = float("inf")
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="non-finite"):
        load_daily_research_forecast(path)


def test_loads_complete_period_level_forecast_grid(tmp_path: Path):
    daily_path = make_bundle(tmp_path)
    period_path = tmp_path / "current_eaqi_period_pm25_pm10_5day_predictions.csv"
    frame, manifest = load_period_research_forecast(period_path, daily_path)
    assert len(frame) == 780
    assert frame["governorate_name"].nunique() == 26
    assert frame["forecast_date"].nunique() == 5
    assert set(frame["period"]) == {"morning", "midday", "evening_night"}
    assert set(frame["pollutant"]) == {"PM25", "PM10"}
    assert manifest["forecast_batch_id"] == "test-batch"


def test_rejects_incomplete_period_grid(tmp_path: Path):
    daily_path = make_bundle(tmp_path)
    period_path = tmp_path / "current_eaqi_period_pm25_pm10_5day_predictions.csv"
    frame = pd.read_csv(period_path)
    frame.iloc[:-1].to_csv(period_path, index=False)
    period_path.with_suffix(period_path.suffix + ".sha256").write_text(
        sha256_file(period_path), encoding="ascii"
    )
    with pytest.raises(ValueError, match="780 unique"):
        load_period_research_forecast(period_path, daily_path)


def test_rejects_operationally_eligible_research_rows(tmp_path: Path):
    daily_path = make_bundle(tmp_path)
    period_path = tmp_path / "current_eaqi_period_pm25_pm10_5day_predictions.csv"
    frame = pd.read_csv(period_path)
    frame.loc[0, "operational_forecast_eligible"] = True
    frame.to_csv(period_path, index=False)
    period_path.with_suffix(period_path.suffix + ".sha256").write_text(
        sha256_file(period_path), encoding="ascii"
    )
    with pytest.raises(ValueError, match="operationally ineligible"):
        load_period_research_forecast(period_path, daily_path)
