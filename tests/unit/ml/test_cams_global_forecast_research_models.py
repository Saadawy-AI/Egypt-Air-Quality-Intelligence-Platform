import numpy as np
import pandas as pd
import xarray as xr
from shapely.geometry import Polygon

from scripts.train_cams_global_forecast_research_models_v3 import (
    aggregate_grid,
    build_grid_masks,
    variable_array,
)


def test_variable_array_selects_requested_forecast_run_and_lead():
    values = np.arange(3 * 2 * 2 * 2, dtype=float).reshape(3, 2, 2, 2)
    dataset = xr.Dataset(
        {
            "pm2p5": (
                ("forecast_period", "forecast_reference_time", "latitude", "longitude"),
                values,
            )
        },
        coords={
            "forecast_period": pd.to_timedelta([0, 24, 48], unit="h"),
            "forecast_reference_time": pd.to_datetime(
                ["2026-11-10T00:00:00Z", "2026-11-10T12:00:00Z"]
            ),
            "latitude": [30.0, 29.6],
            "longitude": [31.0, 31.4],
        },
    )
    actual = variable_array(dataset, "pm2p5", lead_index=1, ref_index=1)
    np.testing.assert_array_equal(actual, values[1, 1])


def test_grid_masks_and_area_weighted_aggregation():
    polygon = Polygon([(30.8, 29.4), (31.6, 29.4), (31.6, 30.2), (30.8, 30.2)])
    polygons = [{"name": "TestGov", "geometry": polygon}]
    latitudes = np.array([30.0, 29.6])
    longitudes = np.array([31.0, 31.4])
    masks = build_grid_masks(latitudes, longitudes, polygons)
    assert int(masks["TestGov"].sum()) == 4
    values = np.array([[10.0, 20.0], [30.0, 40.0]])
    result = aggregate_grid(values, latitudes, masks)
    assert 24.0 < result["TestGov"] < 26.0
