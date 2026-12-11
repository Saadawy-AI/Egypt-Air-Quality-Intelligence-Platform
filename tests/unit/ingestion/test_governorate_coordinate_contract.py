from __future__ import annotations

import pytest

from ingestion.config.governorates import GOVERNORATES


def test_all_governorate_lookup_coordinates_are_unique():
    assert len(GOVERNORATES) == 27
    coordinates = {
        (item["latitude"], item["longitude"]) for item in GOVERNORATES.values()
    }
    assert len(coordinates) == 27


def test_north_sinai_uses_its_own_capmas_polygon_representative_point():
    north_sinai = GOVERNORATES["North Sinai"]
    ismailia = GOVERNORATES["Ismailia"]

    # Validated representative point inside the CAPMAS 2017 North Sinai polygon.
    assert north_sinai["latitude"] == pytest.approx(30.419482, abs=1e-6)
    assert north_sinai["longitude"] == pytest.approx(33.645013, abs=1e-6)
    assert (north_sinai["latitude"], north_sinai["longitude"]) != (
        ismailia["latitude"],
        ismailia["longitude"],
    )
