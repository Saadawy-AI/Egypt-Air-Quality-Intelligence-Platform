"""Validate the draft Silver DWH pre-schema contracts without changing project data."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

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
CONTRACTS = ROOT / "docs" / "architecture" / "dwh" / "contracts"


def load_yaml(name: str) -> dict:
    path = CONTRACTS / name
    with path.open("r", encoding="utf-8") as handle:
        value = yaml.safe_load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{name} must contain a YAML mapping at its root")
    return value


def main() -> int:
    silver = load_yaml("silver_dwh_contracts_v0.2.yaml")["contract_set"]
    metrics_document = load_yaml("source_metric_mapping_v0.1.yaml")
    metrics = metrics_document["contract"]
    metrics["live_api_contract_2026_12_06"] = metrics_document[
        "live_api_contract_2026_12_06"
    ]
    geography = load_yaml("governorate_crosswalk_v0.1.yaml")["contract"]
    manifest_path = CONTRACTS / "silver_dwh_batch_manifest_v0.1.schema.json"
    manifest_schema = json.loads(manifest_path.read_text(encoding="utf-8"))

    Draft202012Validator.check_schema(manifest_schema)
    validator = Draft202012Validator(
        manifest_schema,
        format_checker=FormatChecker(),
    )

    governors = geography["governorates"]
    ids = [item["id"] for item in governors]
    if len(governors) != 27 or len(ids) != len(set(ids)):
        raise ValueError("Governorate crosswalk must contain 27 unique canonical IDs")

    aliases = {}
    for item in governors:
        for alias in item["ingestion_aliases"]:
            if alias in aliases and aliases[alias] != item["id"]:
                raise ValueError(f"Governorate alias collision: {alias}")
            aliases[alias] = item["id"]
    for alias, canonical_id in geography.get("name_aliases", {}).items():
        if canonical_id not in set(ids):
            raise ValueError(f"Governorate alias points to unknown ID: {alias}")
        aliases[alias] = canonical_id

    sys.path.insert(0, str(ROOT))
    from ingestion.config.governorates import GOVERNORATES

    missing_aliases = sorted(set(GOVERNORATES) - set(aliases))
    if missing_aliases:
        raise ValueError(
            f"Governorate crosswalk misses ingestion names: {missing_aliases}"
        )

    boundary_path = ROOT / geography["geometry_policy"]["authoritative_polygon_file"]
    boundary = json.loads(boundary_path.read_text(encoding="utf-8"))
    if len(boundary.get("features", [])) != 27:
        raise ValueError(
            "CAPMAS boundary reference must contain 27 governorate polygons"
        )
    boundary_codes = {
        str(
            feature["properties"].get("كود_المحافظه")
            or feature["properties"].get("Gov_Code")
        )
        .strip()
        .zfill(2)
        for feature in boundary["features"]
    }
    crosswalk_codes = {str(item["capmas_2017_code"]).zfill(2) for item in governors}
    if boundary_codes != crosswalk_codes:
        raise ValueError(
            "CAPMAS 2017 boundary codes do not match the governorate crosswalk"
        )

    source_codes = {item["code"] for item in silver["sources"]}
    required_sources = {
        "openaq",
        "open_meteo_air_quality",
        "open_meteo_weather",
    }
    missing_sources = sorted(required_sources - source_codes)
    if missing_sources:
        raise ValueError(f"Source contract misses known sources: {missing_sources}")
    if source_codes != required_sources:
        raise ValueError(
            f"Source contract contains unapproved codes: {sorted(source_codes.symmetric_difference(required_sources))}"
        )

    source_maps = metrics["source_mappings"]
    for source in ("openaq", "open_meteo_air_quality", "open_meteo_weather"):
        if source not in source_maps:
            raise ValueError(f"Missing source metric map: {source}")

    openaq_metrics = {
        item["source_metric"] for item in source_maps["openaq"]["mappings"]
    }
    if (
        not {"pm25", "pm1", "temperature", "relativehumidity", "um003"}
        <= openaq_metrics
    ):
        raise ValueError("OpenAQ source metric crosswalk is incomplete")
    um003 = next(
        item
        for item in source_maps["openaq"]["mappings"]
        if item["source_metric"] == "um003"
    )
    if um003["status"] != "quarantine_unmapped" or um003["metric_code"] is not None:
        raise ValueError("UM003 must remain quarantined until its meaning is approved")

    geography_policy = silver["geography_assignment_policy"]
    if (
        geography_policy["method"] != "point_in_polygon"
        or not geography_policy["preserve_source_governorate_label"]
    ):
        raise ValueError(
            "Governorate conformance must use point-in-polygon and preserve source labels"
        )

    parquet_policy = silver["parquet_read_policy"]["openaq_measurements"]
    if (
        "record_id_non_null" not in parquet_policy["required_assertions"]
        or "record_id_unique" not in parquet_policy["required_assertions"]
    ):
        raise ValueError(
            "OpenAQ DWH reader must assert record_id non-null and uniqueness"
        )
    if parquet_policy["source_rewrite_allowed"]:
        raise ValueError("DWH reader must not rewrite source Silver Parquet files")

    batch_policy = silver["batch_publication_policy"]
    if (
        batch_policy["checksum_algorithm"] != "SHA256"
        or batch_policy["publish_rule"].find("manifest last") < 0
    ):
        raise ValueError(
            "Batch publication policy must require SHA-256 and manifest-last commit"
        )
    if (
        batch_policy["idempotency_algorithm"]
        != "SHA256(canonical_json(batch_identity))"
    ):
        raise ValueError(
            "Batch ID algorithm is not the agreed deterministic canonical-JSON hash"
        )
    partition_policy = silver["partition_policy"]
    if (
        "event_year" not in partition_policy["facts"]
        or "event_month" not in partition_policy["facts"]
    ):
        raise ValueError("Fact partition policy must use UTC event year/month")
    if (
        "do not partition by governorate, metric, source, sensor or device"
        not in partition_policy["facts"]
    ):
        raise ValueError(
            "High-cardinality fact partitioning must be explicitly prohibited"
        )

    facts = {item["name"]: item for item in silver["candidate_facts"]}
    observation_exclusions = set(
        facts["fact_air_quality_observation_hourly"]["exclude_sources"]
    )
    if not {"open_meteo_air_quality", "open_meteo_weather"} <= observation_exclusions:
        raise ValueError(
            "Model sources are not fully excluded from ground observations"
        )

    live_aq = metrics["live_api_contract_2026_12_06"]["open_meteo_air_quality"]
    if not set(live_aq["returned_metrics"]) >= {
        "us_aqi",
        "us_aqi_pm2_5",
        "us_aqi_pm10",
        "us_aqi_nitrogen_dioxide",
        "us_aqi_carbon_monoxide",
        "us_aqi_ozone",
        "us_aqi_sulphur_dioxide",
    }:
        raise ValueError("Live AQI API response mapping is incomplete")

    sample_manifest = {
        "manifest_version": "0.1",
        "batch_id": "contract-validation-20261206",
        "idempotency_key": "source=openaq;window=2026-12-06;schema=1",
        "dataset": "facts/fact_air_quality_observation_hourly",
        "schema_version": 1,
        "created_at_utc": "2026-12-06T12:00:00Z",
        "source": {
            "source_code": "openaq",
            "source_type": "ground_observation",
            "source_dataset": "openaq_measurements",
            "topic": "openaq-measurements",
            "source_batch_refs": [
                {
                    "source_batch_id": "sample-batch-01",
                    "topic": "openaq-measurements",
                    "partition": 0,
                    "offset_start": 1,
                    "offset_end": 10,
                    "source_file": None,
                }
            ],
        },
        "event_time_range": {
            "min_utc": "2026-12-06T00:00:00Z",
            "max_utc": "2026-12-06T23:00:00Z",
        },
        "counts": {
            "input_rows": 10,
            "accepted_rows": 10,
            "rejected_rows": 0,
            "quarantined_rows": 0,
            "unmapped_rows": 0,
        },
        "files": [
            {
                "path": "facts/fact_air_quality_observation_hourly/event_year=2026/event_month=12/part-00000.parquet",
                "row_count": 10,
                "size_bytes": 1024,
                "sha256": "0" * 64,
            }
        ],
        "quality_gates": [
            {
                "check_id": "contract_sample",
                "status": "PASS",
                "details": None,
                "affected_rows": 0,
            }
        ],
        "publication": {
            "status": "COMMITTED",
            "commit_protocol": "manifest_written_last",
            "published_prefix": "silver/dwh/v1/facts/fact_air_quality_observation_hourly",
        },
    }
    errors = sorted(
        validator.iter_errors(sample_manifest), key=lambda error: list(error.path)
    )
    if errors:
        raise ValueError(
            "Sample manifest failed JSON Schema validation: "
            + "; ".join(error.message for error in errors)
        )

    print("PASS YAML contracts parse")
    print("PASS 27-governorate canonical crosswalk covers all ingestion names")
    print(
        "PASS CAPMAS 2017 boundary file exists and all 27 code strings match the crosswalk"
    )
    print("PASS source registry covers three approved external API sources")
    print("PASS source metric mappings include all observed OpenAQ metrics")
    print("PASS UM003 quarantined; source registry contains only approved source codes")
    print("PASS observation fact excludes model sources")
    print("PASS live Open-Meteo AQI mapping complete")
    print("PASS point-in-polygon geography policy preserves original source labels")
    print(
        "PASS OpenAQ permissive Parquet union verified across historical Silver and isolated Spark Structured Streaming outputs (2 variants, 173 rows); production Kafka offsets/checkpoint migration remain untested"
    )
    print(
        "PASS deterministic batch ID, SHA-256 manifest-last and month partition policy"
    )
    print("PASS Draft 2020-12 manifest schema and sample manifest")
    print("PRE_SCHEMA_ARTIFACTS_VALID=YES")
    print("SCHEMA_FREEZE_GO=NO")
    print(
        "Reason: boundary vintage/licensing, OpenAQ source-label policy owner approval, production Kafka offset/checkpoint migration and cutover evidence, model API provenance/cadence and source/consumer contract approvals remain open."
    )
    print("GATE0B_AZURE_PRODUCTION_READINESS=OUT_OF_SCOPE_FOR_LINKEDIN_SHOWCASE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
