import pandas as pd

from ml.evaluation.audit_eac4_3period_aggregation import build_period_frame


def _source_for_two_days():
    rows = []
    hours = [2, 5, 8, 11, 14, 17, 20, 23]
    for day in [1, 2]:
        for hour in hours:
            rows.append(
                {
                    "valid_time_cairo": f"2024-01-{day:02d} {hour:02d}:00:00",
                    "local_date": f"2024-01-{day:02d}",
                    "local_hour": hour,
                    "governorate_code": "24",
                    "governorate_name": "Minya",
                    "pm25_ug_m3": float(day * 10 + hour),
                    "spatial_coverage_percent": 100.0,
                    "effective_grid_cells": 8.0,
                }
            )
    return pd.DataFrame(rows)


def test_night_period_attributes_after_midnight_samples_to_start_date():
    periods = build_period_frame(_source_for_two_days())
    jan1 = periods[periods["period_local_date"] == pd.Timestamp("2024-01-01").date()]
    jan1_night = jan1[jan1["period_code"] == "EVENING_NIGHT"].iloc[0]

    assert jan1_night["valid_samples"] == 4
    assert jan1_night["expected_samples"] == 4
    assert bool(jan1_night["strict_complete"]) is True


def test_period_sample_expectations_follow_three_hour_source_cadence():
    periods = build_period_frame(_source_for_two_days())
    jan1 = periods[periods["period_local_date"] == pd.Timestamp("2024-01-01").date()]
    counts = jan1.set_index("period_code")["valid_samples"].to_dict()

    assert counts == {"EVENING_NIGHT": 4, "MIDDAY": 2, "MORNING": 2}


def test_right_edge_truncated_night_is_not_marked_complete():
    periods = build_period_frame(_source_for_two_days())
    jan2_night = periods[
        (periods["period_local_date"] == pd.Timestamp("2024-01-02").date())
        & (periods["period_code"] == "EVENING_NIGHT")
    ].iloc[0]

    assert jan2_night["valid_samples"] == 2
    assert jan2_night["expected_samples"] == 4
    assert bool(jan2_night["strict_complete"]) is False


def test_missing_pm25_sample_fails_strict_completeness():
    source = _source_for_two_days()
    source.loc[
        (source["local_date"] == "2024-01-01") & (source["local_hour"] == 8),
        "pm25_ug_m3",
    ] = None
    periods = build_period_frame(source)
    morning = periods[
        (periods["period_local_date"] == pd.Timestamp("2024-01-01").date())
        & (periods["period_code"] == "MORNING")
    ].iloc[0]

    assert morning["valid_samples"] == 1
    assert bool(morning["strict_complete"]) is False
