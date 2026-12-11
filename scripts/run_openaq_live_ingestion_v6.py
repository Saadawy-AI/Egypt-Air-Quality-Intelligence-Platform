"""Run one bounded OpenAQ-only live ingestion into the local Kafka Bronze topic.

This runner intentionally does not call Open-Meteo, Airflow, Databricks, Event Hubs,
or any cloud job. It requires exact-response lineage for every record before publish.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ingestion.config.kafka_security import (
    BROKER_LOCAL,
    broker_kind,
    default_bootstrap_servers,
)
from ingestion.config.settings import settings
from ingestion.openaq.client import OpenAQClient
from ingestion.openaq.pipeline import fetch_normalized_latest_records
from ingestion.openaq.publisher import OpenAQPublisher
from ingestion.producers.kafka_producer import KafkaProducerClient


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
OUTPUT_ROOT = ROOT / "data/staging/openaq_live_ingestion"
EXPECTED_BOOTSTRAP = {
    "localhost:9092",
    "127.0.0.1:9092",
    "kafka:29092",
}
EXPECTED_TOPIC = "openaq-measurements"
MAX_LOCATIONS = 50
MAX_RECORDS = 10_000


def _parse_lineage(record: dict) -> dict:
    metadata = record.get("metadata")
    if not isinstance(metadata, dict):
        raise RuntimeError("A normalized OpenAQ record has no metadata object.")
    raw = metadata.get("source_response_lineage_json")
    if not isinstance(raw, str):
        raise RuntimeError("A normalized OpenAQ record has no response lineage JSON.")
    try:
        lineage = json.loads(raw)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            "A normalized OpenAQ record has malformed response lineage."
        ) from error
    if not isinstance(lineage, dict):
        raise RuntimeError("A normalized OpenAQ response lineage is not an object.")

    measurement = lineage.get("measurement_response")
    sensors = lineage.get("sensor_metadata_responses")
    locations = lineage.get("location_metadata_responses")
    if (
        not isinstance(measurement, dict)
        or not isinstance(sensors, list)
        or not sensors
    ):
        raise RuntimeError("Measurement or sensor response evidence is incomplete.")
    if not isinstance(locations, list) or not locations:
        raise RuntimeError("Location catalogue response evidence is incomplete.")

    required = [measurement, *sensors, *locations]
    for descriptor in required:
        digest = descriptor.get("response_body_sha256")
        if (
            descriptor.get("binding_status") != "bound_to_exact_http_response"
            or not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            or not isinstance(descriptor.get("response_received_at_utc"), str)
        ):
            raise RuntimeError(
                "An OpenAQ response descriptor failed exact-response validation."
            )

    if lineage.get("provider_availability_verified") is not False:
        raise RuntimeError(
            "OpenAQ provider availability must remain explicitly unverified."
        )
    return lineage


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    if broker_kind() != BROKER_LOCAL:
        raise RuntimeError(
            "Refusing to publish: this run is restricted to the local Kafka broker."
        )
    bootstrap = default_bootstrap_servers()
    if bootstrap not in EXPECTED_BOOTSTRAP:
        raise RuntimeError(
            f"Refusing unexpected local Kafka bootstrap target: {bootstrap!r}."
        )
    if settings.KAFKA_OPENAQ_TOPIC != EXPECTED_TOPIC:
        raise RuntimeError(
            f"Refusing unexpected OpenAQ topic {settings.KAFKA_OPENAQ_TOPIC!r}; "
            f"expected {EXPECTED_TOPIC!r}."
        )
    if not settings.OPENAQ_API_KEY:
        raise RuntimeError("OPENAQ_API_KEY is not configured.")

    started_at = datetime.now(timezone.utc)
    run_ref = f"openaq_live_{started_at.strftime('%Y%m%dT%H%M%SZ')}_{uuid4().hex[:8]}"
    run_dir = OUTPUT_ROOT / run_ref
    if run_dir.exists():
        raise RuntimeError(f"Refusing to overwrite existing run directory: {run_dir}")

    client = None
    producer = None
    summary = {
        "run_ref": run_ref,
        "status": "STARTED",
        "started_at_utc": started_at.isoformat(),
        "broker_kind": BROKER_LOCAL,
        "bootstrap_servers": bootstrap,
        "topic": EXPECTED_TOPIC,
        "source": "OpenAQ API v3 only",
        "cloud_actions": False,
        "open_meteo_called": False,
        "databricks_called": False,
        "eventhubs_used": False,
    }

    try:
        client = OpenAQClient()
        locations = client.get_all_egypt_locations()
        if not locations:
            raise RuntimeError("OpenAQ returned no Egypt locations.")
        if len(locations) > MAX_LOCATIONS:
            raise RuntimeError(
                f"OpenAQ returned {len(locations)} locations, above safety cap {MAX_LOCATIONS}."
            )

        location_response_batches = client.get_response_batches("/locations")
        records, rejected = fetch_normalized_latest_records(
            client,
            locations,
            extraction_run_ref=run_ref,
        )

        location_failures = [
            item
            for item in rejected
            if any(
                str(error).startswith("Location processing failed:")
                or "Missing, incomplete, or invalid exact HTTP response lineage"
                in str(error)
                for error in item.get("errors", [])
            )
        ]
        if location_failures:
            raise RuntimeError(
                f"OpenAQ had {len(location_failures)} location-level or lineage failures; "
                "the run was not published."
            )
        if not records:
            raise RuntimeError(
                "OpenAQ returned no publishable records after validation."
            )
        if len(records) > MAX_RECORDS:
            raise RuntimeError(
                f"OpenAQ produced {len(records)} records, above safety cap {MAX_RECORDS}."
            )

        lineages = [_parse_lineage(record) for record in records]
        measurement_hashes = {
            item["measurement_response"]["response_body_sha256"] for item in lineages
        }
        sensor_hashes = {
            descriptor["response_body_sha256"]
            for item in lineages
            for descriptor in item["sensor_metadata_responses"]
        }
        location_hashes = {
            descriptor["response_body_sha256"]
            for item in lineages
            for descriptor in item["location_metadata_responses"]
        }
        retrieved_at_count = sum(
            bool(item["measurement_response"].get("response_received_at_utc"))
            for item in lineages
        )

        response_manifest = {
            "schema_version": "1.0",
            "run_ref": run_ref,
            "captured_at_utc": datetime.now(timezone.utc).isoformat(),
            "locations_endpoint": location_response_batches,
            "per_location": {},
        }
        for location in locations:
            location_id = location.get("id")
            if location_id is None:
                continue
            response_manifest["per_location"][str(location_id)] = {
                "sensor_catalogue": client.get_response_batches(
                    f"/locations/{location_id}/sensors"
                ),
                "latest_measurements": client.get_response_batches(
                    f"/locations/{location_id}/latest"
                ),
            }

        summary.update(
            {
                "location_count": len(locations),
                "valid_records": len(records),
                "rejected_records": len(rejected),
                "records_with_complete_exact_response_lineage": len(lineages),
                "records_with_measurement_retrieval_timestamp": retrieved_at_count,
                "unique_measurement_response_hashes": len(measurement_hashes),
                "unique_sensor_metadata_response_hashes": len(sensor_hashes),
                "unique_location_metadata_response_hashes": len(location_hashes),
                "provider_availability_verified_records": 0,
                "status": "VALIDATED_READY_TO_PUBLISH",
            }
        )

        # Preserve the exact run payload and response evidence before attempting
        # publication, so a broker outage does not require another API fetch.
        _write_json(run_dir / "normalized_records.json", {"records": records})
        _write_json(run_dir / "http_response_manifest.json", response_manifest)
        _write_json(run_dir / "ingestion_summary.json", summary)

        producer = KafkaProducerClient(bootstrap_servers=bootstrap)
        publishing = OpenAQPublisher(producer_client=producer).publish(records)
        producer.flush()
        summary["publishing"] = {
            "total": publishing["total"],
            "sent": publishing["sent"],
            "failed": publishing["failed"],
            "success_rate_percent": publishing["success_rate"],
        }
        if publishing["failed"] or publishing["sent"] != len(records):
            summary["status"] = "PARTIAL_PUBLISH_FAILURE"
            _write_json(run_dir / "ingestion_summary.json", summary)
            raise RuntimeError(
                f"Kafka acknowledged {publishing['sent']} of {len(records)} OpenAQ records."
            )

        summary["status"] = "PUBLISHED_TO_LOCAL_KAFKA"
        summary["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        _write_json(run_dir / "ingestion_summary.json", summary)
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    except Exception as error:
        if summary.get("status") != "PARTIAL_PUBLISH_FAILURE":
            summary["status"] = "FAILED"
        summary["error_type"] = type(error).__name__
        summary["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        _write_json(run_dir / "ingestion_summary.json", summary)
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        raise
    finally:
        if producer is not None:
            producer.close()
        if client is not None:
            client.close()


if __name__ == "__main__":
    main()
