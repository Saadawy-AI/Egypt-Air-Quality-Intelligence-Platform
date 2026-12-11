"""Area-weighted GFS grid-to-governorate mapping and aggregation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from shapely import transform as shapely_transform
from shapely.geometry import box, shape


def _spherical_equal_area_coordinates(coordinates: np.ndarray) -> np.ndarray:
    """Spherical cylindrical equal-area coordinates (constant scale omitted)."""
    return np.column_stack(
        (
            np.radians(coordinates[:, 0]),
            np.sin(np.radians(coordinates[:, 1])),
        )
    )


def _equal_area(geometry):
    return shapely_transform(
        geometry, _spherical_equal_area_coordinates, include_z=False
    )


def build_governorate_grid_weights(
    latitudes: Iterable[float],
    longitudes: Iterable[float],
    geojson_path: str | Path,
    *,
    resolution_degrees: float = 0.25,
    minimum_coverage: float = 0.995,
) -> pd.DataFrame:
    """Build area-weighted cell intersections for every CAPMAS governorate.

    The transformation x=lambda, y=sin(phi) is proportional to spherical
    surface area, so polygon/cell intersections are area weighted without
    depending on a projection library.
    """
    lats = [float(value) for value in latitudes]
    lons = [float(value) for value in longitudes]
    if not lats or not lons:
        raise ValueError("Latitude and longitude axes must be non-empty")
    half = resolution_degrees / 2.0
    cells = []
    for lat in lats:
        for lon in lons:
            geographic_cell = box(lon - half, lat - half, lon + half, lat + half)
            cells.append(
                {
                    "latitude": lat,
                    "longitude": lon,
                    "bounds": geographic_cell.bounds,
                    "geometry": _equal_area(geographic_cell),
                }
            )

    geojson = json.loads(Path(geojson_path).read_text(encoding="utf-8"))
    features = geojson.get("features")
    if not isinstance(features, list) or len(features) != 27:
        raise ValueError("Expected the validated 27-governorate CAPMAS GeoJSON")
    records = []
    for feature in features:
        props = feature.get("properties") or {}
        code = str(props.get("governorate_code", "")).zfill(2)
        name = str(props.get("governorate_name_en", ""))
        polygon = shape(feature["geometry"])
        if not polygon.is_valid:
            raise ValueError(f"Invalid CAPMAS polygon for governorate {code}")
        equal_area_polygon = _equal_area(polygon)
        total_area = float(equal_area_polygon.area)
        if not np.isfinite(total_area) or total_area <= 0:
            raise ValueError(f"Invalid polygon area for governorate {code}")

        min_x, min_y, max_x, max_y = polygon.bounds
        intersection_areas = []
        for cell in cells:
            cell_min_x, cell_min_y, cell_max_x, cell_max_y = cell["bounds"]
            if (
                cell_max_x <= min_x
                or cell_min_x >= max_x
                or cell_max_y <= min_y
                or cell_min_y >= max_y
            ):
                continue
            area = float(equal_area_polygon.intersection(cell["geometry"]).area)
            if area > total_area * 1e-14:
                intersection_areas.append((cell["latitude"], cell["longitude"], area))

        covered_area = sum(item[2] for item in intersection_areas)
        coverage = covered_area / total_area
        if coverage < minimum_coverage or coverage > 1.005:
            raise ValueError(
                f"Grid coverage for {code} {name} is {coverage:.6f}; "
                f"required >= {minimum_coverage:.6f}. Expand the NCSS bbox."
            )
        for latitude, longitude, area in intersection_areas:
            records.append(
                {
                    "governorate_code": code,
                    "governorate_name": name,
                    "latitude": latitude,
                    "longitude": longitude,
                    "intersection_area_equal_area": area,
                    "weight": area / covered_area,
                    "spatial_coverage_ratio": coverage,
                }
            )

    weights = pd.DataFrame.from_records(records)
    if weights["governorate_code"].nunique() != 27:
        raise ValueError("Spatial mapping did not cover all 27 governorates")
    sums = weights.groupby("governorate_code")["weight"].sum()
    if not np.allclose(sums.to_numpy(), 1.0, atol=1e-9):
        raise ValueError("Governorate spatial weights do not sum to one")
    return weights.sort_values(
        ["governorate_code", "latitude", "longitude"]
    ).reset_index(drop=True)


def aggregate_grid_field(
    values: np.ndarray,
    latitudes: Iterable[float],
    longitudes: Iterable[float],
    weights: pd.DataFrame,
    *,
    minimum_value_coverage: float = 0.999999,
) -> pd.DataFrame:
    """Area-weight one complete 2-D GFS field to all governorates.

    Missing grid values are never imputed. A governorate is rejected if the
    available finite-value weight is below the declared threshold.
    """
    lats = [float(value) for value in latitudes]
    lons = [float(value) for value in longitudes]
    array = np.asarray(values, dtype=float)
    if array.shape != (len(lats), len(lons)):
        raise ValueError(
            f"Grid shape {array.shape} does not match {(len(lats), len(lons))}"
        )
    grid = pd.DataFrame(
        {
            "latitude": np.repeat(lats, len(lons)),
            "longitude": np.tile(lons, len(lats)),
            "value": array.reshape(-1),
        }
    )
    joined = weights.merge(
        grid, on=["latitude", "longitude"], how="left", validate="many_to_one"
    )
    if joined["value"].isna().any():
        raise ValueError(
            "Spatial weights reference grid cells absent from the GFS subset"
        )
    results = []
    for code, group in joined.groupby("governorate_code", sort=True):
        finite = np.isfinite(group["value"].to_numpy(dtype=float))
        available_weight = float(group.loc[finite, "weight"].sum())
        if available_weight < minimum_value_coverage or not finite.all():
            raise ValueError(
                f"Missing/non-finite GFS values for governorate {code}; "
                f"finite weight={available_weight:.9f}"
            )
        estimate = float(
            np.dot(
                group["value"].to_numpy(dtype=float),
                group["weight"].to_numpy(dtype=float),
            )
        )
        results.append(
            {
                "governorate_code": str(code).zfill(2),
                "value": estimate,
                "available_grid_weight": available_weight,
                "spatial_coverage_ratio": float(
                    group["spatial_coverage_ratio"].iloc[0]
                ),
            }
        )
    result = pd.DataFrame(results)
    if len(result) != 27:
        raise ValueError("Expected one spatial aggregate for each of 27 governorates")
    return result
