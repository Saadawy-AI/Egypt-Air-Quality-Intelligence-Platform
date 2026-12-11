from datetime import date, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from ml.evaluation.audit_cams_eac4_multiseason_periods import (
    expected_native_times,
    local_boundary,
)

TZ = ZoneInfo("Africa/Cairo")


def _expected_night(day: date) -> pd.DatetimeIndex:
    start = local_boundary(day, time(18))
    end = local_boundary(day + timedelta(days=1), time(6))
    return expected_native_times(start, end)


def test_winter_evening_night_has_four_native_samples():
    assert len(_expected_night(date(2025, 1, 15))) == 4


def test_spring_forward_evening_night_has_three_native_samples():
    # Egypt advanced clocks during this local night in 2025.
    assert len(_expected_night(date(2025, 4, 24))) == 3


def test_fall_back_evening_night_has_five_native_samples():
    # Egypt returned to standard time during this local night in 2025.
    assert len(_expected_night(date(2025, 10, 30))) == 5


def test_morning_and_midday_each_have_two_native_samples_in_all_seasons():
    for day in (
        date(2025, 1, 15),
        date(2025, 4, 24),
        date(2025, 7, 15),
        date(2025, 10, 30),
    ):
        morning = expected_native_times(
            local_boundary(day, time(6)), local_boundary(day, time(12))
        )
        midday = expected_native_times(
            local_boundary(day, time(12)), local_boundary(day, time(18))
        )
        assert len(morning) == 2
        assert len(midday) == 2


def test_period_end_boundary_is_exclusive():
    day = date(2025, 1, 15)
    samples = expected_native_times(
        local_boundary(day, time(6)), local_boundary(day, time(12))
    )
    local_samples = samples.tz_convert(TZ)
    assert all(6 <= x.hour < 12 for x in local_samples)
