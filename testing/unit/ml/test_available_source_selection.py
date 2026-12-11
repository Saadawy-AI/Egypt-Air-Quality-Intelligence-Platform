from scripts.build_available_source_selection import (
    PANEL_ROLES,
    verify_primary_research_model,
)


def test_selected_panel_role_register_covers_all_nineteen_source_panels():
    assert len(PANEL_ROLES) == 19
    assert "cams_global_forecast_20261110_20261117_v3_forecast_panel" in PANEL_ROLES
    assert "openaq_station_pm25" in PANEL_ROLES
    assert "open_meteo_weather_bronze" in PANEL_ROLES
    assert "capmas_governorate_dimension" in PANEL_ROLES


def test_primary_five_day_research_model_is_approved_and_integrity_verified():
    result = verify_primary_research_model()

    assert result["status"] == "verified_research_training_artifacts"
    assert result["cohort_rows"] == 81120
    assert result["governorates"] == 26
    assert result["forecast_origins"] == 104
    assert result["horizon_days"] == 5
    assert set(result["models"]) == {"PM25", "PM10"}
    assert all(
        model["beats_baseline_on_both_mae_rmse"] for model in result["models"].values()
    )
    assert result["point_in_time_features_verified"] is False
    assert result["operational_forecast_eligible"] is False
