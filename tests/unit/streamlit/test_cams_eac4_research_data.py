from __future__ import annotations

import pandas as pd

from cams_eac4_research_data import load_cams_eac4_map_frame


def test_shared_cams_loader_selects_required_columns_and_normalizes_codes(tmp_path):
    source = pd.DataFrame(
        [
            {
                "valid_time_utc": "2025-01-01T00:00:00Z",
                "valid_time_cairo": "2025-01-01T02:00:00+02:00",
                "local_date": "2025-01-01",
                "local_hour": 2,
                "local_period_code": "P00_08",
                "local_period_label": "00:00-08:00",
                "governorate_code": 1,
                "governorate_name": " Cairo ",
                "pm25_ug_m3": 21.5,
                "spatial_coverage_percent": 100.0,
                "matched_grid_cells": 2,
                "source_year": 2025,
                "unused_large_text": "not loaded into dashboard memory",
            }
        ]
    )
    path = tmp_path / "cams_map.csv"
    source.to_csv(path, index=False)

    load_cams_eac4_map_frame.clear()
    try:
        first = load_cams_eac4_map_frame(str(path), path.stat().st_mtime_ns)
        second = load_cams_eac4_map_frame(str(path), path.stat().st_mtime_ns)

        assert first is second
        assert "unused_large_text" not in first.columns
        assert first.loc[0, "governorate_code"] == "01"
        assert first.loc[0, "governorate_name"] == "Cairo"
        assert first.loc[0, "pm25_ug_m3"] == 21.5
        assert first.loc[0, "local_date"] == "2025-01-01"
    finally:
        load_cams_eac4_map_frame.clear()
