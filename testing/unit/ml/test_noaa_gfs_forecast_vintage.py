from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from ml.evaluation.noaa_gfs_forecast_vintage import (
    build_forecast_week,
    weekly_target_starts,
)
from ml.evaluation.noaa_gfs_spatial import (
    aggregate_grid_field,
    build_governorate_grid_weights,
)


def test_forecast_week_has_21_non_overlapping_three_period_slots():
    slots = build_forecast_week("2025-01-02")
    assert len(slots) == 21
    assert len({item.forecast_lead_hours for item in slots}) == 21
    assert min(item.forecast_lead_hours for item in slots) > 0
    assert slots[0].forecast_origin_utc.endswith("00:00:00Z")
    assert max(item.forecast_lead_hours for item in slots) <= 186
    assert all(item.forecast_lead_hours % 3 == 0 for item in slots)
    assert {item.period for item in slots} == {"morning", "midday", "evening_night"}


@pytest.mark.parametrize("start_date", ["2024-04-24", "2024-04-25", "2025-07-01"])
def test_dst_transition_weeks_remain_on_gfs_three_hour_grid(start_date):
    slots = build_forecast_week(start_date)
    assert len(slots) == 21
    assert all(item.forecast_lead_hours % 3 == 0 for item in slots)
    assert max(item.forecast_lead_hours for item in slots) <= 186


def test_12z_fallback_supports_seven_local_days_within_174_hours():
    slots = build_forecast_week("2025-01-02", issue_hour_utc=12)
    assert len(slots) == 21
    assert slots[0].forecast_origin_utc.endswith("12:00:00Z")
    assert max(item.forecast_lead_hours for item in slots) <= 186
    assert all(item.forecast_lead_hours % 3 == 0 for item in slots)


def test_18z_cycle_fallback_is_valid_for_2024_09_16_archive_gap():
    slots = build_forecast_week("2024-09-16", issue_hour_utc=18)
    assert len(slots) == 21
    assert slots[0].forecast_origin_utc == "2024-09-15T18:00:00Z"
    assert max(item.forecast_lead_hours for item in slots) == 165
    assert all(item.forecast_lead_hours > 0 for item in slots)
    assert all(item.forecast_lead_hours % 3 == 0 for item in slots)


def test_weekly_target_schedule_is_non_overlapping_and_bounded():
    starts = weekly_target_starts("2024-01-01", "2025-12-31", stride_days=7)
    assert len(starts) == 104
    assert starts[0] == date(2024, 1, 1)
    assert starts[-1].isoformat() == "2025-12-22"
    with pytest.raises(ValueError):
        weekly_target_starts("2024-01-01", "2024-02-01", stride_days=6)


def _synthetic_geojson(path: Path):
    features = []
    for index in range(27):
        x0 = index * 0.5
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "governorate_code": str(index + 1).zfill(2),
                    "governorate_name_en": f"Test {index + 1}",
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[x0, 0], [x0 + 0.5, 0], [x0 + 0.5, 0.5], [x0, 0.5], [x0, 0]]
                    ],
                },
            }
        )
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    return path


def test_area_weights_cover_all_polygons_and_sum_to_one(tmp_path):
    geojson = _synthetic_geojson(tmp_path / "gov.geojson")
    lats = [0.125, 0.375]
    lons = sorted(
        {index * 0.5 + offset for index in range(27) for offset in (0.125, 0.375)}
    )
    weights = build_governorate_grid_weights(
        lats, lons, geojson, resolution_degrees=0.25
    )
    assert weights["governorate_code"].nunique() == 27
    sums = weights.groupby("governorate_code")["weight"].sum().to_numpy()
    assert np.allclose(sums, 1.0)


def test_area_weighted_grid_aggregation_is_deterministic(tmp_path):
    geojson = _synthetic_geojson(tmp_path / "gov.geojson")
    lats = [0.125, 0.375]
    lons = [index * 0.5 + offset for index in range(27) for offset in (0.125, 0.375)]
    weights = build_governorate_grid_weights(
        lats, lons, geojson, resolution_degrees=0.25
    )
    values = np.tile(np.asarray(lons, dtype=float), (2, 1))
    out = aggregate_grid_field(values, lats, lons, weights)
    assert len(out) == 27
    first = out.loc[out["governorate_code"] == "01", "value"].iloc[0]
    assert first == pytest.approx(0.25)
