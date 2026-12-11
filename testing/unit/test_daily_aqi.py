import pandas as pd
import pytest

from ml.inference.daily_aqi import calculate_daily_aqi


def test_weighted_24h_and_dominant_pollutant():
    rows = []
    for pollutant, values in {
        "PM25": {"MORNING": 10, "MIDDAY": 20, "EVENING_NIGHT": 30},
        "PM10": {"MORNING": 40, "MIDDAY": 50, "EVENING_NIGHT": 60},
    }.items():
        for period, value in values.items():
            rows.append(
                {
                    "governorate_code": "01",
                    "forecast_date": "2026-12-11",
                    "period_code": period,
                    "pollutant": pollutant,
                    "prediction_ug_m3": value,
                }
            )
    result = calculate_daily_aqi(pd.DataFrame(rows))
    assert len(result) == 1
    assert result.iloc[0]["pm25_daily_mean_24h_ug_m3"] == pytest.approx(22.5)
    assert result.iloc[0]["pm10_daily_mean_24h_ug_m3"] == pytest.approx(52.5)
    assert result.iloc[0]["dominant_pollutant"] == "PM25"
    assert result.iloc[0]["averaging_period_hours"] == 24


def test_incomplete_day_fails_closed():
    frame = pd.DataFrame(
        [
            {
                "governorate_code": "01",
                "forecast_date": "2026-12-11",
                "period_code": "MORNING",
                "pollutant": "PM25",
                "prediction_ug_m3": 10,
            }
        ]
    )
    with pytest.raises(ValueError, match="Incomplete 24h"):
        calculate_daily_aqi(frame)


def test_duplicate_period_fails():
    rows = []
    for period in ("MORNING", "MIDDAY", "EVENING_NIGHT", "MORNING"):
        rows.append(
            {
                "governorate_code": "01",
                "forecast_date": "2026-12-11",
                "period_code": period,
                "pollutant": "PM25",
                "prediction_ug_m3": 10,
            }
        )
    with pytest.raises(ValueError, match="Duplicate"):
        calculate_daily_aqi(pd.DataFrame(rows))
