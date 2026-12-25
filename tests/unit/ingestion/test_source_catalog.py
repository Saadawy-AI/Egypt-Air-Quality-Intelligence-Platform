from copy import deepcopy
import json
from pathlib import Path

from ingestion.config.settings import settings
from ingestion.sources import SOURCE_REGISTRY
from ingestion.sources.catalog import (
    build_ingestion_readiness_summary,
    load_source_catalog,
    validate_source_catalog,
)


ROOT = Path(__file__).resolve().parents[3]


def test_source_catalog_loads_and_covers_all_declared_source_families():
    catalog = load_source_catalog()
    source_ids = {source["source_id"] for source in catalog["sources"]}

    assert {
        "open_meteo_air_quality",
        "open_meteo_weather",
        "openaq_station_observations",
        "cams_global_forecast",
        "noaa_gfs_forecast",
        "cams_eac4_pm_reanalysis",
        "cams_eac4_auxiliary_reanalysis",
        "cams_global_analysis",
        "chmesr_official_monitoring",
        "eeaa_official_monitoring",
        "nasa_geos_cf",
        "ecmwf_aifs_compo",
        "capmas_governorate_geography",
        "eaqi_cross_source_diagnostics",
    }.issubset(source_ids)


def test_runtime_clients_match_existing_ingestion_registry_exactly():
    catalog = load_source_catalog()
    declared = {
        source["runtime_source_code"]
        for source in catalog["sources"]
        if source["runtime_source_code"] is not None
    }
    assert declared == set(SOURCE_REGISTRY)


def test_correlated_cams_access_paths_share_independence_group():
    catalog = load_source_catalog()
    by_id = {source["source_id"]: source for source in catalog["sources"]}

    assert (
        by_id["open_meteo_air_quality"]["independence_group"]
        == by_id["cams_global_forecast"]["independence_group"]
    )


def test_catalog_fails_closed_when_candidate_is_marked_operational_without_gate():
    catalog = load_source_catalog()
    broken = deepcopy(catalog)
    candidate = next(
        source
        for source in broken["sources"]
        if source["source_id"] == "ecmwf_aifs_compo"
    )
    candidate["operational_predictor_eligible"] = True

    errors = validate_source_catalog(broken)
    assert any("PASS gate" in error for error in errors)


def test_partner_delivery_sources_retain_authorization_and_intake_templates():
    catalog = load_source_catalog()
    official = [
        source
        for source in catalog["sources"]
        if source["source_id"]
        in {
            "chmesr_official_monitoring",
            "eeaa_official_monitoring",
        }
    ]
    assert len(official) == 2
    assert all(source["authorization_status"] for source in official)
    assert all(source["intake_templates"] for source in official)
    assert all(
        source["runtime_status"] == "awaiting_data_delivery" for source in official
    )


def test_summary_does_not_claim_operational_or_label_eligibility():
    summary = build_ingestion_readiness_summary()
    assert summary["source_count"] == 14
    assert summary["implemented_runtime_clients"] == 3
    assert summary["operational_predictor_eligible_sources"] == 0
    assert summary["training_label_eligible_sources"] == 0


def test_duplicate_source_ids_are_rejected():
    catalog = load_source_catalog()
    broken = deepcopy(catalog)
    broken["sources"].append(deepcopy(broken["sources"][0]))

    errors = validate_source_catalog(broken)
    assert any("duplicate source_id" in error for error in errors)


def test_enabled_client_cannot_point_to_missing_runtime_adapter():
    catalog = load_source_catalog()
    broken = deepcopy(catalog)
    broken["sources"][0]["runtime_source_code"] = "nonexistent"

    errors = validate_source_catalog(broken)
    assert any("not in SOURCE_REGISTRY" in error for error in errors)


def test_catalog_version_and_project_geography_are_explicit():
    catalog = load_source_catalog()
    assert catalog["catalog_version"] == "1.1.0"
    assert catalog["effective_date"] == "2026-12-25"
    assert catalog["geography"]["target_governorates"] == 27
    assert "source_specific_coverage" in catalog["geography"]


def test_canonical_and_ingestion_catalog_copies_are_byte_identical():
    canonical = ROOT / "01_Data_Sources" / "Registry" / "catalog.json"
    mirror = (
        ROOT
        / "02_Data_Ingestion"
        / "Collectors"
        / "ingestion"
        / "sources"
        / "catalog.json"
    )
    assert canonical.read_bytes() == mirror.read_bytes()
    assert json.loads(canonical.read_text(encoding="utf-8"))["catalog_version"] == "1.1.0"


def test_open_meteo_catalog_variable_lists_match_exact_runtime_request_lists():
    catalog = load_source_catalog()
    by_id = {source["source_id"]: source for source in catalog["sources"]}
    assert by_id["open_meteo_air_quality"]["variables"] == (
        settings.OPEN_METEO_AIR_QUALITY_VARIABLES
    )
    assert by_id["open_meteo_weather"]["variables"] == (
        settings.OPEN_METEO_WEATHER_VARIABLES
    )
    assert len(by_id["open_meteo_air_quality"]["variables"]) == 15
    assert by_id["open_meteo_air_quality"]["aqi_standard"] == "United States AQI (US AQI)"


def test_open_meteo_aqi_documentation_does_not_promote_request_max_to_forecast_guarantee():
    catalog = load_source_catalog()
    source = next(
        item for item in catalog["sources"] if item["source_id"] == "open_meteo_air_quality"
    )
    assert source["request_contract"]["configured_forecast_days_request"] == 7
    assert source["product_characteristics"]["documented_forecast_length_days"] == 5
    assert source["operational_predictor_eligible"] is False
    assert source["training_label_eligible"] is False


def test_open_aq_parameter_scope_and_inventory_are_snapshot_scoped():
    catalog = load_source_catalog()
    source = next(
        item for item in catalog["sources"] if item["source_id"] == "openaq_station_observations"
    )
    snapshot = source["inventory_snapshot"]
    assert source["variables"] == [
        "sensor.parameter.name (dynamic; read from each OpenAQ sensor record)"
    ]
    assert snapshot["observed_at_utc"].startswith("2026-12-10")
    assert snapshot["pm25_sensors"] == 4
    assert snapshot["pm10_sensors"] == 0
    assert snapshot["training_labels_approved"] == 0
    assert source["training_label_eligible"] is False
    assert source["runtime_configuration"]["optional_when_unconfigured"] is True


def test_live_open_meteo_probe_distinguishes_request_axis_from_non_null_forecast_coverage():
    catalog = load_source_catalog()
    by_id = {source["source_id"]: source for source in catalog["sources"]}
    air_quality = by_id["open_meteo_air_quality"]["live_response_probe"]
    weather = by_id["open_meteo_weather"]["product_characteristics"]["live_response_probe"]

    assert air_quality["locations_returned"] == 27
    assert air_quality["requested_variable_count"] == 15
    assert air_quality["minimum_common_future_hours_all_15_variables"] == 104
    assert air_quality["requested_forecast_days"] == 7
    assert air_quality["missing_variable_names"] == []
    assert weather["locations_returned"] == 27
    assert weather["future_complete_hours_all_6_variables_per_location"] == 163
    assert weather["returned_hourly_slots_per_location"] == 168


def test_cams_native_and_api_served_cadence_are_not_mislabeled_as_a_conflict():
    catalog = load_source_catalog()
    source = next(
        item for item in catalog["sources"] if item["source_id"] == "open_meteo_air_quality"
    )
    metadata = source["model_metadata_binding"]
    assert source["product_characteristics"]["documented_native_temporal_resolution"] == "3-hourly"
    assert "interpolated" in source["product_characteristics"]["api_response_time_axis"]
    assert "does not contradict" in metadata["served_vs_native_cadence_semantics"]
    assert "3600 seconds is not evidence" in metadata["served_vs_native_cadence_semantics"]
    assert metadata["status"] == "latest_model_metadata_not_bound_to_individual_response"


def test_geographic_exclusion_is_scoped_only_to_cams_global_grid_pilot():
    catalog = load_source_catalog()
    geography = catalog["geography"]
    assert geography["target_governorates"] == 27
    cams = next(
        item for item in geography["source_specific_coverage"]
        if item["source_id"] == "cams_global_forecast"
    )
    assert cams["qualified_governorates"] == 26
    assert cams["excluded_from_that_grid_pilot"] == "Damietta"
    assert "not be generalized" in cams["scope_warning"]


def test_runtime_summary_exposes_orchestration_and_openaq_optional_auth():
    summary = build_ingestion_readiness_summary()
    assert summary["implemented_runtime_clients"] == 3
    assert summary["scheduled_orchestration_sources"] == 3
    assert summary["optional_auth_runtime_clients"] == 1
    routes = {route["source_id"]: route for route in summary["routes"]}
    assert routes["openaq_station_observations"]["route_status"] == (
        "CLIENT_IMPLEMENTED_OPTIONAL_AUTH"
    )
    assert routes["open_meteo_air_quality"]["route_status"] == (
        "CLIENT_IMPLEMENTED_SCHEDULED"
    )
    assert routes["open_meteo_weather"]["route_status"] == (
        "CLIENT_IMPLEMENTED_SCHEDULED"
    )
