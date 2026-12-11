from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from seasonal_analytics import (
    SEASON_ORDER,
    build_daily_governorate_profile,
    build_national_daily_profile,
    build_season_coverage,
)

ROOT = Path(__file__).resolve().parents[3]
ANALYTICS_DIR = ROOT / "06_Lakehouse_Storage" / "Analytics_Data"
SEASONAL_CSV = ANALYTICS_DIR / "cams_eac4_map_research_2024_2025.csv"
SEASONAL_MANIFEST = (
    ANALYTICS_DIR / "cams_eac4_map_research_2024_2025_manifest.json"
)
CAPMAS_GEOJSON = ANALYTICS_DIR / "capmas_governorates_2017_validated.geojson"

_REQUIRED_ARTIFACTS = (SEASONAL_CSV, SEASONAL_MANIFEST, CAPMAS_GEOJSON)


def _is_materialized_lfs_object(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        return not path.read_bytes()[:128].startswith(
            b"version https://git-lfs.github.com/spec/v1"
        )
    except OSError:
        return False


@pytest.mark.skipif(
    not all(_is_materialized_lfs_object(path) for path in _REQUIRED_ARTIFACTS),
    reason="Seasonal CAMS/CAPMAS Git LFS artifacts are not materialized in this checkout.",
)
def test_real_seasonal_cams_dataset_and_capmas_boundaries_are_dashboard_ready():
    manifest = json.loads(SEASONAL_MANIFEST.read_text(encoding="utf-8"))
    assert manifest["status"] == "RESEARCH_ONLY_NOT_VALIDATED_GOLD_NOT_PRODUCTION"
    assert int(manifest["governorates"]) == 27

    source = pd.read_csv(
        SEASONAL_CSV,
        dtype={"governorate_code": "string"},
    )
    assert len(source) == int(manifest["row_count"])
    assert source["local_date"].nunique() == int(manifest["unique_dates"])
    assert source["governorate_code"].astype(str).str.zfill(2).nunique() == 27

    daily = build_daily_governorate_profile(source)
    assert not daily.empty
    assert daily["governorate_code"].nunique() == 27
    assert not daily.duplicated(["local_date", "governorate_code"]).any()

    coverage = build_season_coverage(daily)
    assert not coverage.empty
    assert set(coverage["season"]).issubset(set(SEASON_ORDER))
    assert set(coverage["season"]) == set(SEASON_ORDER)

    national = build_national_daily_profile(daily)
    if not national.empty:
        assert national["governorates"].eq(27).all()

    geojson = json.loads(CAPMAS_GEOJSON.read_text(encoding="utf-8"))
    assert geojson.get("type") == "FeatureCollection"
    features = geojson.get("features")
    assert isinstance(features, list) and len(features) == 27

    boundary_codes = {
        str(feature.get("properties", {}).get("governorate_code", ""))
        .strip()
        .zfill(2)
        for feature in features
    }
    assert "" not in boundary_codes
    assert boundary_codes == set(daily["governorate_code"].astype(str))
    assert all(
        isinstance(feature.get("geometry"), dict)
        and feature["geometry"].get("type") in {"Polygon", "MultiPolygon"}
        for feature in features
    )
