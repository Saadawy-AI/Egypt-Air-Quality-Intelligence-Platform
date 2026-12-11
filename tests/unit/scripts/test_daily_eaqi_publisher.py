from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from scripts.publish_daily_eaqi_five_day_forecast import build_daily_table  # noqa: E402


def test_daily_publisher_builds_130_governorate_date_rows(tmp_path: Path) -> None:
    features, daily = [], []
    for code in range(1, 27):
        for day in pd.date_range("2026-12-12", periods=5, freq="D"):
            for period in ("morning", "midday", "evening_night"):
                features.append(
                    {
                        "governorate_code": f"{code:02d}",
                        "governorate_name": f"Governorate {code}",
                        "forecast_date": day.date().isoformat(),
                        "period": period,
                    }
                )
            daily.append(
                {
                    "governorate_code": f"{code:02d}",
                    "forecast_date": day.date().isoformat(),
                    "pm25_daily_mean_24h_ug_m3": 12.34,
                    "pm10_daily_mean_24h_ug_m3": 23.45,
                    "aqi": 55,
                    "aqi_category": "Moderate",
                    "dominant_pollutant": "PM25",
                    "aqi_standard": "US_EPA_AQI_2024_PM_BREAKPOINTS",
                }
            )
    pd.DataFrame(features).to_csv(
        tmp_path / "current_noaa_gfs_model_features.csv", index=False
    )
    pd.DataFrame(daily).to_csv(tmp_path / "daily_aqi_research_24h.csv", index=False)
    rows = build_daily_table(tmp_path)
    assert len(rows) == 130
    assert len({row["governorate_code"] for row in rows}) == 26
    assert len({row["forecast_date"] for row in rows}) == 5
    assert rows[0]["PM25_daily_mean_24h_ug_m3"] == 12.34
    assert rows[0]["AQI_24h"] == 55
