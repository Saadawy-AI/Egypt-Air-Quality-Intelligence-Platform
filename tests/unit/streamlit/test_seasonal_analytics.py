from __future__ import annotations

import pandas as pd
import pytest

from streamlit.seasonal_analytics import (
    build_daily_governorate_profile,
    build_national_daily_profile,
    build_season_coverage,
    expected_season_dates,
    season_for_date,
)


@pytest.mark.parametrize(
    ("date", "expected_season", "expected_year"),
    [
        ("2024-01-15", "Winter", 2024),
        ("2024-12-15", "Winter", 2025),
        ("2025-03-01", "Spring", 2025),
        ("2025-06-01", "Summer", 2025),
        ("2025-09-01", "Autumn", 2025),
    ],
)
def test_northern_hemisphere_season_assignment(date, expected_season, expected_year):
    assert season_for_date(date) == (expected_season, expected_year)


def test_winter_expected_dates_cross_calendar_year():
    dates = expected_season_dates("Winter", 2025)
    assert dates[0] == pd.Timestamp("2024-12-01")
    assert dates[-1] == pd.Timestamp("2025-02-28")
    assert len(dates) == 90


def test_winter_2024_is_partial_but_winter_2025_is_complete():
    dates = list(pd.date_range("2024-01-01", "2024-02-29", freq="D"))
    dates += list(pd.date_range("2024-12-01", "2025-02-28", freq="D"))
    rows = [
        {
            "local_date": day,
            "season": season_for_date(day)[0],
            "season_year": season_for_date(day)[1],
            "governorate_code": f"{code:02d}",
            "governorate_name": f"Governorate {code}",
            "daily_mean_pm25_ug_m3": 20.0 + code,
            "observed_3hourly_instants": 8,
        }
        for day in dates
        for code in range(1, 28)
    ]
    coverage = build_season_coverage(pd.DataFrame(rows)).set_index(
        ["season_year", "season"]
    )
    winter_2024 = coverage.loc[(2024, "Winter")]
    winter_2025 = coverage.loc[(2025, "Winter")]
    assert winter_2024["coverage_status"] == "PARTIAL"
    assert winter_2024["months_present"] == 2
    assert winter_2024["days_observed"] == 60
    assert winter_2025["coverage_status"] == "COMPLETE"
    assert winter_2025["months_present"] == 3
    assert winter_2025["days_observed"] == 90


def test_daily_profile_uses_one_mean_per_governorate_day():
    hourly = pd.DataFrame(
        [
            {
                "valid_time_utc": timestamp,
                "local_date": "2025-03-01",
                "governorate_code": "1",
                "governorate_name": " Cairo ",
                "pm25_ug_m3": value,
                "spatial_coverage_percent": 100.0,
            }
            for timestamp, value in [
                ("2025-03-01T00:00:00Z", 10.0),
                ("2025-03-01T03:00:00Z", 20.0),
                ("2025-03-01T06:00:00Z", 30.0),
            ]
        ]
    )
    daily = build_daily_governorate_profile(hourly)
    assert len(daily) == 1
    assert daily.loc[0, "governorate_code"] == "01"
    assert daily.loc[0, "governorate_name"] == "Cairo"
    assert daily.loc[0, "daily_mean_pm25_ug_m3"] == 20.0
    assert daily.loc[0, "season"] == "Spring"
    assert daily.loc[0, "season_year"] == 2025


def test_daily_profile_rejects_duplicate_instant_governorate_keys():
    row = {
        "valid_time_utc": "2025-03-01T00:00:00Z",
        "local_date": "2025-03-01",
        "governorate_code": "01",
        "governorate_name": "Cairo",
        "pm25_ug_m3": 10.0,
    }
    with pytest.raises(ValueError, match="duplicate"):
        build_daily_governorate_profile(pd.DataFrame([row, row]))


def test_national_profile_is_unweighted_and_excludes_partial_coverage_days():
    rows = [
        {
            "local_date": pd.Timestamp("2025-03-01"),
            "season_year": 2025,
            "season": "Spring",
            "calendar_year": 2025,
            "calendar_month": 3,
            "governorate_code": f"{code:02d}",
            "daily_mean_pm25_ug_m3": 10.0 if code == 1 else 30.0,
        }
        for code in range(1, 28)
    ]
    rows.extend(
        [
            {
                "local_date": pd.Timestamp("2025-03-02"),
                "season_year": 2025,
                "season": "Spring",
                "calendar_year": 2025,
                "calendar_month": 3,
                "governorate_code": f"{code:02d}",
                "daily_mean_pm25_ug_m3": 999.0,
            }
            for code in (1, 2)
        ]
    )
    result = build_national_daily_profile(pd.DataFrame(rows))
    assert len(result) == 1
    assert result.loc[0, "pm25_mean"] == pytest.approx((10.0 + 26 * 30.0) / 27)
    assert result.loc[0, "governorates"] == 27
