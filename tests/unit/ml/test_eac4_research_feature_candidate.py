from __future__ import annotations

import numpy as np
import pandas as pd

from ml.evaluation.build_eac4_research_feature_candidate import (
    build_feature_candidate,
)


def test_features_use_prior_periods_only_and_keep_pollutants_separate():
    feature_rows = []
    target_rows = []
    for code, name in [("01", "Cairo"), ("02", "Giza")]:
        for day in pd.date_range("2024-01-01", periods=8, freq="D"):
            for period_i, period in enumerate(["morning", "midday", "evening_night"]):
                row = {
                    "year": day.year,
                    "governorate_code": code,
                    "governorate_name": name,
                    "period_start_date": day.date().isoformat(),
                    "period": period,
                    "period_start_utc": pd.Timestamp(day, tz="UTC")
                    + np.timedelta64(period_i * 6, "h"),
                }
                for variable in ("t2m", "d2m", "u10", "v10", "msl"):
                    row[variable] = float(day.day * 10 + period_i)
                feature_rows.append(row)
                for pollutant in ("PM25", "PM10"):
                    target_rows.append(
                        {
                            **{
                                k: row[k]
                                for k in [
                                    "year",
                                    "governorate_code",
                                    "governorate_name",
                                    "period_start_date",
                                    "period",
                                ]
                            },
                            "pollutant": pollutant,
                            "value": float(day.day + period_i),
                            "unit": "ug/m3",
                            "source_cohort": "cams_eac4_reanalysis",
                            "target_semantics": "modeled_reanalysis_value",
                            "source_dataset_version": "test",
                            "source_record_id": f"{code}:{day.date()}:{period}:{pollutant}",
                            "valid_sample_count": 2,
                            "expected_sample_count": 2,
                            "coverage_ratio": 1.0,
                            "quality_status": "research_only",
                        }
                    )
    feature_frame = pd.DataFrame(feature_rows)
    result, feature_columns, summary = build_feature_candidate(
        pd.DataFrame(target_rows), feature_frame
    )
    assert summary["governorates"] == 2
    assert set(result["pollutant"]) == {"PM25", "PM10"}
    assert result["point_in_time_eligible"].eq(False).all()
    assert "t2m" not in feature_columns
    assert "lag1_t2m" in feature_columns

    row = result.iloc[0]
    series = (
        feature_frame[feature_frame["governorate_code"] == row["governorate_code"]]
        .sort_values("period_start_utc")
        .reset_index(drop=True)
    )
    current = series[
        (series["period_start_date"] == row["period_start_date"])
        & (series["period"] == row["period"])
    ].iloc[0]
    current_idx = series.index[
        (series["period_start_date"] == row["period_start_date"])
        & (series["period"] == row["period"])
    ][0]
    previous = series.iloc[current_idx - 1]
    assert row["lag1_t2m"] == previous["t2m"]
    assert row["lag1_t2m"] != current["t2m"]
    assert summary["all_feature_values_finite"] is True
