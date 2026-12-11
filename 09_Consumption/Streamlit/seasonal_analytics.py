"""CAMS EAC4 seasonal analytics transformations (no Streamlit dependency)."""

from __future__ import annotations

from calendar import monthrange

import pandas as pd

SEASON_ORDER = ("Winter", "Spring", "Summer", "Autumn")
SEASON_MONTHS = {
    "Winter": (12, 1, 2),
    "Spring": (3, 4, 5),
    "Summer": (6, 7, 8),
    "Autumn": (9, 10, 11),
}


def season_for_date(value: object) -> tuple[str, int]:
    """Return northern-hemisphere meteorological season and season-ending year."""
    timestamp = pd.Timestamp(value)
    month = int(timestamp.month)
    if month in (12, 1, 2):
        return "Winter", int(timestamp.year + (month == 12))
    if month in (3, 4, 5):
        return "Spring", int(timestamp.year)
    if month in (6, 7, 8):
        return "Summer", int(timestamp.year)
    return "Autumn", int(timestamp.year)


def expected_season_dates(season: str, season_year: int) -> pd.DatetimeIndex:
    if season not in SEASON_MONTHS:
        raise ValueError(f"Unknown season: {season}")
    if season == "Winter":
        start = pd.Timestamp(season_year - 1, 12, 1)
        end = pd.Timestamp(season_year, 2, monthrange(season_year, 2)[1])
    else:
        months = SEASON_MONTHS[season]
        start = pd.Timestamp(season_year, months[0], 1)
        end = pd.Timestamp(
            season_year, months[-1], monthrange(season_year, months[-1])[1]
        )
    return pd.date_range(start, end, freq="D")


def build_daily_governorate_profile(hourly: pd.DataFrame) -> pd.DataFrame:
    """Aggregate native 3-hourly values to one daily mean per governorate."""
    required = {
        "valid_time_utc",
        "local_date",
        "governorate_code",
        "governorate_name",
        "pm25_ug_m3",
    }
    missing = sorted(required - set(hourly.columns))
    if missing:
        raise ValueError(f"Hourly source is missing columns: {missing}")

    frame = hourly.copy()
    frame["valid_time_utc"] = pd.to_datetime(
        frame["valid_time_utc"], utc=True, errors="coerce"
    )
    frame["local_date"] = pd.to_datetime(
        frame["local_date"], errors="coerce"
    ).dt.normalize()
    frame["governorate_code"] = (
        frame["governorate_code"].astype("string").str.strip().str.zfill(2)
    )
    frame["governorate_name"] = frame["governorate_name"].astype("string").str.strip()
    frame["pm25_ug_m3"] = pd.to_numeric(frame["pm25_ug_m3"], errors="coerce")

    check_columns = [
        "valid_time_utc",
        "local_date",
        "governorate_code",
        "governorate_name",
        "pm25_ug_m3",
    ]
    if frame[check_columns].isna().any().any():
        raise ValueError(
            "Hourly source contains null time, governorate or PM2.5 values."
        )
    if frame["pm25_ug_m3"].lt(0).any():
        raise ValueError("Hourly source contains negative PM2.5 values.")
    if frame.duplicated(["valid_time_utc", "governorate_code"]).any():
        raise ValueError("Hourly source contains duplicate timestamp/governorate rows.")

    aggregations = {
        "daily_mean_pm25_ug_m3": ("pm25_ug_m3", "mean"),
        "observed_3hourly_instants": ("pm25_ug_m3", "count"),
    }
    if "spatial_coverage_percent" in frame.columns:
        frame["spatial_coverage_percent"] = pd.to_numeric(
            frame["spatial_coverage_percent"], errors="coerce"
        )
        aggregations["mean_spatial_coverage_percent"] = (
            "spatial_coverage_percent",
            "mean",
        )

    daily = (
        frame.groupby(
            ["local_date", "governorate_code", "governorate_name"],
            as_index=False,
            dropna=False,
        )
        .agg(**aggregations)
        .sort_values(["local_date", "governorate_code"])
        .reset_index(drop=True)
    )
    season_parts = daily["local_date"].map(season_for_date)
    daily["season"] = season_parts.map(lambda value: value[0])
    daily["season_year"] = season_parts.map(lambda value: value[1]).astype(int)
    daily["calendar_year"] = daily["local_date"].dt.year
    daily["calendar_month"] = daily["local_date"].dt.month
    return daily


def build_season_coverage(daily: pd.DataFrame) -> pd.DataFrame:
    """Calculate calendar-date and governorate completeness for each season."""
    required = {"local_date", "season", "season_year", "governorate_code"}
    missing = sorted(required - set(daily.columns))
    if missing:
        raise ValueError(f"Daily profile is missing fields: {missing}")

    rows = []
    for (season_year, season), group in daily.groupby(
        ["season_year", "season"], sort=False
    ):
        expected = expected_season_dates(str(season), int(season_year))
        observed = pd.DatetimeIndex(group["local_date"].drop_duplicates().sort_values())
        expected_set = set(expected)
        observed_set = set(observed)
        expected_months = set(SEASON_MONTHS[str(season)])
        months_present = len(
            expected_months.intersection(set(int(value) for value in observed.month))
        )
        daily_governorate_coverage = group.groupby("local_date")[
            "governorate_code"
        ].nunique()
        complete_days = int((daily_governorate_coverage == 27).sum())
        observed_expected_days = len(expected_set.intersection(observed_set))
        rows.append(
            {
                "season_year": int(season_year),
                "season": str(season),
                "months_present": months_present,
                "months_expected": 3,
                "complete_days": complete_days,
                "days_observed": observed_expected_days,
                "days_expected": len(expected),
                "date_coverage_pct": observed_expected_days / len(expected) * 100.0,
                "coverage_status": (
                    "COMPLETE"
                    if months_present == 3 and complete_days == len(expected)
                    else "PARTIAL"
                ),
                "period_start": expected.min().date().isoformat(),
                "period_end": expected.max().date().isoformat(),
            }
        )
    result = pd.DataFrame(rows)
    result["_season_order"] = result["season"].map(
        {name: index for index, name in enumerate(SEASON_ORDER)}
    )
    return (
        result.sort_values(["season_year", "_season_order"])
        .drop(columns="_season_order")
        .reset_index(drop=True)
    )


def build_national_daily_profile(daily: pd.DataFrame) -> pd.DataFrame:
    """Equal-weight daily mean across all 27 governors; partial days are excluded."""
    coverage = daily.groupby("local_date")["governorate_code"].nunique()
    complete_dates = coverage[coverage == 27].index
    complete_daily = daily[daily["local_date"].isin(complete_dates)]
    return (
        complete_daily.groupby(
            ["local_date", "season_year", "season", "calendar_year", "calendar_month"],
            as_index=False,
        )
        .agg(
            pm25_mean=("daily_mean_pm25_ug_m3", "mean"),
            pm25_max_governorate=("daily_mean_pm25_ug_m3", "max"),
            governorates=("governorate_code", "nunique"),
        )
        .sort_values("local_date")
        .reset_index(drop=True)
    )


def season_label(season: str, season_year: int) -> str:
    return f"{season} {season_year}"
