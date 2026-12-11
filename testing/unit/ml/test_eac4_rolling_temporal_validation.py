from __future__ import annotations

import pandas as pd

from ml.evaluation.run_eac4_rolling_temporal_validation import WINDOWS


def test_rolling_windows_are_contiguous_and_non_overlapping():
    parsed = [
        (name, pd.Timestamp(start), pd.Timestamp(end)) for name, start, end in WINDOWS
    ]
    assert parsed[0][1] == pd.Timestamp("2024-07-01")
    for index, (_, start, end) in enumerate(parsed):
        assert start < end
        if index:
            assert parsed[index - 1][2] == start


def test_rolling_windows_cover_all_four_seasons():
    months = set()
    for _, start, end in WINDOWS:
        months.update(pd.date_range(start, end, inclusive="left", freq="D").month)
    assert {12, 1, 2}.issubset(months)
    assert {3, 4, 5}.issubset(months)
    assert {6, 7, 8}.issubset(months)
    assert {9, 10, 11}.issubset(months)


def test_rolling_windows_stop_at_dataset_horizon():
    assert WINDOWS[-1][2] == "2026-01-01"
    assert WINDOWS[-1][1] == "2025-09-13"
