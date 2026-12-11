"""Validate the EAQI multi-source panel release without fitting any model."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
OUT = ROOT / "data/processed/ml_multisource_v4"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_panel(registry: dict, name: str) -> pd.DataFrame:
    meta = registry["panels"][name]
    path = ROOT / meta["file"]
    assert path.is_file(), name
    assert sha256(path) == meta["sha256"], name
    frame = pd.read_parquet(path)
    assert len(frame) == meta["rows"], name
    assert frame.columns.is_unique, name
    return frame


def main() -> None:
    registry = json.loads((OUT / "panel_manifest.json").read_text(encoding="utf-8"))
    assert registry["status"] == "RESEARCH_PREPARATION_ONLY_NOT_TRAINING_APPROVAL"
    assert len(registry["panels"]) == 19
    assert len(registry["source_read_warnings"]) == 22

    eac4_3h_targets = load_panel(registry, "eac4_reanalysis_3hourly_targets")
    assert len(eac4_3h_targets) == 315792
    assert set(eac4_3h_targets["pollutant_code"]) == {"PM25", "PM10"}
    assert not eac4_3h_targets["availability_verified"].fillna(False).any()

    eac4_3h_single = load_panel(registry, "eac4_reanalysis_3hourly_single_level")
    assert len(eac4_3h_single) == 1263168
    assert set(eac4_3h_single["variable_code"].unique()) == {
        "pm1",
        "t2m",
        "d2m",
        "u10",
        "v10",
        "msl",
        "aod550",
        "duaod550",
    }

    eac4_3h_gases = load_panel(registry, "eac4_reanalysis_3hourly_trace_gases_level60")
    assert len(eac4_3h_gases) == 789480
    assert set(eac4_3h_gases["variable_code"].unique()) == {
        "co",
        "no2",
        "no",
        "go3",
        "so2",
    }
    assert set(eac4_3h_gases["model_level"].unique()) == {60}

    eac4_fused = load_panel(registry, "eac4_reanalysis_3hourly_fused_research_matrix")
    assert len(eac4_fused) == 157896
    assert eac4_fused["governorate_code"].nunique() == 27
    assert eac4_fused["valid_time_utc"].nunique() == 5848
    assert not eac4_fused.duplicated(["valid_time_utc", "governorate_code"]).any()
    assert not eac4_fused["point_in_time_eligible"].fillna(False).any()
    fused_features = [
        "target_pm25_reanalysis_ug_m3",
        "target_pm10_reanalysis_ug_m3",
        "pm1",
        "t2m",
        "d2m",
        "u10",
        "v10",
        "msl",
        "aod550",
        "duaod550",
        "co",
        "no2",
        "no",
        "go3",
        "so2",
    ]
    assert eac4_fused[fused_features].notna().all().all()

    eac4 = load_panel(registry, "eac4_reanalysis_targets")
    assert len(eac4) == 117990
    assert set(eac4["target_semantics"]) == {"reanalysis_pollutant_output"}
    assert not eac4["availability_verified"].fillna(False).any()

    eac4_weather = load_panel(registry, "eac4_reanalysis_weather")
    assert len(eac4_weather) == 884925
    assert set(eac4_weather["target_semantics"]) == {"reanalysis_weather_output"}
    assert not eac4_weather["availability_verified"].fillna(False).any()

    eac4_single = load_panel(registry, "eac4_additional_single_level")
    assert len(eac4_single) == 473688
    assert set(eac4_single["variable_code"].unique()) == {
        "pm1",
        "t2m",
        "d2m",
        "u10",
        "v10",
        "msl",
        "aod550",
        "duaod550",
    }
    assert not eac4_single["availability_verified"].fillna(False).any()

    gases = load_panel(registry, "eac4_additional_trace_gases_level60")
    assert len(gases) == 296055
    assert set(gases["variable_code"].unique()) == {"co", "go3", "no", "no2", "so2"}
    assert set(gases["model_level"].unique()) == {60}
    assert not gases["availability_verified"].fillna(False).any()

    aq = load_panel(registry, "openaq_station_pm25")
    assert len(aq) == 20116 and aq["station_id"].nunique() == 3
    assert set(aq["target_semantics"]) == {"station_observation"}
    assert aq["valid_time_utc"].notna().all()

    aq_weather = load_panel(registry, "openaq_station_weather")
    assert len(aq_weather) == 162
    assert set(aq_weather["target_semantics"]) == {"station_observation"}

    om_aq = load_panel(registry, "open_meteo_air_quality_bronze")
    assert len(om_aq) == 1258572
    assert not om_aq["availability_verified"].fillna(False).any()
    assert om_aq["quality_status"].eq("synthetic_test").sum() == 3
    assert om_aq["model_run_id"].isna().all()

    om_weather = load_panel(registry, "open_meteo_weather_bronze")
    assert len(om_weather) == 974010
    assert not om_weather["availability_verified"].fillna(False).any()
    assert om_weather["model_run_id"].isna().all()

    openaq_bronze = load_panel(registry, "openaq_measurements_bronze")
    assert len(openaq_bronze) == 1015

    analysis = load_panel(registry, "cams_global_analysis_diagnostic")
    assert len(analysis) == 7128
    assert set(analysis["target_semantics"]) == {"analysis_pollutant_output"}
    assert analysis["valid_time_utc"].nunique() == 4

    matched = load_panel(registry, "openaq_cams_eac4_cross_source_diagnostics")
    assert len(matched) == 9767
    assert not matched["ground_truth_equivalent"].fillna(False).any()
    assert not matched["point_in_time_eligible"].fillna(False).any()

    horizon = load_panel(registry, "openaq_pm25_horizon_feature_snapshot")
    assert len(horizon) == 14912
    assert set(horizon["series"].dropna().unique()) == {"Cairo"}

    for name in (
        "cams_global_forecast_20261110_20261117_v3_forecast_panel",
        "cams_global_forecast_20261118_20261125_v1_forecast_panel",
    ):
        forecast = load_panel(registry, name)
        assert len(forecast) == 1664
        assert forecast["init_time_utc"].nunique() == 16
        assert set(forecast["horizon_hours"]) == {24, 48}
        assert forecast["governorate"].nunique() == 26
        assert not forecast["availability_verified"].fillna(False).any()
        assert forecast["model_run_id"].isna().all()
        assert set(forecast["record_role"]) == {"reference"}

    geography = load_panel(registry, "capmas_governorate_dimension")
    assert len(geography) == 27
    assert geography["governorate_code"].nunique() == 27

    print("MULTISOURCE_V4_VALIDATION_PASSED")
    print(
        "panels=",
        len(registry["panels"]),
        "read_warnings=",
        len(registry["source_read_warnings"]),
    )
    print(
        "EAC4 3-hourly targets/single/gases/fused=",
        len(eac4_3h_targets),
        len(eac4_3h_single),
        len(eac4_3h_gases),
        len(eac4_fused),
    )
    print(
        "EAC4 target/weather/auxiliary/gases=",
        len(eac4),
        len(eac4_weather),
        len(eac4_single),
        len(gases),
    )
    print(
        "OpenAQ PM2.5/station weather/Bronze=",
        len(aq),
        len(aq_weather),
        len(openaq_bronze),
    )
    print("Open-Meteo AQ/weather Bronze=", len(om_aq), len(om_weather))
    print(
        "CAMS forecast cohort records=",
        1664 * 2,
        "analysis diagnostics=",
        len(analysis),
    )
    print("cross-source diagnostics=", len(matched), "horizon features=", len(horizon))
    print("CAPMAS governorates=", len(geography))


if __name__ == "__main__":
    main()
