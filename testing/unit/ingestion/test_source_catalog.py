from copy import deepcopy

from ingestion.sources import SOURCE_REGISTRY
from ingestion.sources.catalog import (
    build_ingestion_readiness_summary,
    load_source_catalog,
    validate_source_catalog,
)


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
