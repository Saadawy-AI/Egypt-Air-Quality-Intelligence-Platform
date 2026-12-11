"""One-off OpenAQ PM2.5 historical backfill.

Dry-run by default. Use --export-jsonl for a historical offline load, or
--publish with --recent-days for watermark-safe recent streaming records.
"""

import argparse
import json
import uuid
from pathlib import Path
from datetime import datetime, timedelta, timezone

from ingestion.config.governorates import GOVERNORATES
from ingestion.processors.normalizer import normalize_openaq_measurement
from ingestion.processors.validator import get_validation_errors
from ingestion.producers.kafka_producer import KafkaProducerClient
from ingestion.openaq.publisher import OpenAQPublisher
from ingestion.openaq.client import OpenAQClient
from ingestion.utils.logger import get_logger
from ingestion.utils.openaq_coordinate_quality import (
    assess_openaq_location_coordinates,
)
from ingestion.utils.source_batch import build_source_batch_metadata
from ingestion.utils.source_envelope import (
    build_source_envelope,
    derive_source_batch_ref,
)


logger = get_logger("OpenAQHistoricalBackfill")
YEAR_WINDOW = timedelta(days=365)
TARGET_PARAMETER = "pm25"


def _parse_utc(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _format_utc(value):
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _governorate_for_location(location):
    candidates = (
        location.get("name"),
        location.get("locality"),
    )
    for candidate in candidates:
        if candidate in GOVERNORATES:
            return candidate
    return None


def collect_historical_pm25(
    client,
    recent_days=None,
    extraction_run_ref=None,
):
    # Pass --extraction-run-ref to resume the same extraction occurrence after
    # a process restart. A new invocation otherwise receives a new run scope.
    extraction_run_ref = extraction_run_ref or (
        f"openaq_historical_backfill:{uuid.uuid4()}"
    )
    locations = client.get_all_egypt_locations()
    records = []
    skipped_sensors = 0
    sensors_seen = 0

    for location in locations:
        location_id = location.get("id")
        if location_id is None:
            continue

        governorate = _governorate_for_location(location)
        coordinate_quality = assess_openaq_location_coordinates(location, governorate)
        sensors = client.get_sensors(location_id)

        for sensor in sensors:
            parameter = (sensor.get("parameter") or {}).get("name")
            if (parameter or "").strip().lower() != TARGET_PARAMETER:
                continue

            sensors_seen += 1
            first = (sensor.get("datetimeFirst") or {}).get("utc")
            last = (sensor.get("datetimeLast") or {}).get("utc")
            if not first or not last:
                skipped_sensors += 1
                logger.warning(
                    "Skipping PM2.5 sensor without complete history metadata | sensor_id=%s",
                    sensor.get("id"),
                )
                continue

            start = _parse_utc(first)
            end = _parse_utc(last)
            if recent_days is not None:
                if end < datetime.now(timezone.utc) - timedelta(days=recent_days):
                    logger.info(
                        "Skipping inactive PM2.5 sensor outside recent window | sensor_id=%s",
                        sensor.get("id"),
                    )
                    continue
                start = max(start, end - timedelta(days=recent_days))
            if end < start:
                skipped_sensors += 1
                continue

            cursor = start
            sensor_records = 0
            while cursor <= end:
                window_end = min(cursor + YEAR_WINDOW, end)
                measurements = client.get_hourly_measurements(
                    sensor.get("id"),
                    _format_utc(cursor),
                    _format_utc(window_end),
                )
                endpoint = f"/sensors/{sensor.get('id')}/hours"
                requested_time_range = {
                    "start": _format_utc(cursor),
                    "end": _format_utc(window_end),
                }
                request_parameters = {
                    "sensor_id": sensor.get("id"),
                    "datetime_from": requested_time_range["start"],
                    "datetime_to": requested_time_range["end"],
                    "pagination": "all_pages",
                    "page_size": getattr(client, "limit", None),
                }
                response_payload = {
                    "location": location,
                    "sensor": sensor,
                    "measurements": measurements,
                }
                batch_metadata = build_source_batch_metadata(
                    source_code="openaq",
                    dataset="openaq_measurements",
                    retrieval_mode="historical",
                    endpoint=endpoint,
                    request_parameters=request_parameters,
                    requested_time_range=requested_time_range,
                    response_payload=response_payload,
                )
                source_batch_ref = derive_source_batch_ref(
                    extraction_run_ref=extraction_run_ref,
                    source_code="openaq",
                    dataset="openaq_measurements",
                    endpoint=endpoint,
                    retrieval_mode="historical",
                    request_parameters=request_parameters,
                    requested_time_range=requested_time_range,
                )
                source_envelope = build_source_envelope(
                    source_code="openaq",
                    dataset="openaq_measurements",
                    source_batch_ref=source_batch_ref,
                    extraction_run_ref=extraction_run_ref,
                    retrieved_at_utc=batch_metadata["retrieval_timestamp_utc"],
                    retrieval_mode="historical",
                    endpoint=endpoint,
                    request_parameters=request_parameters,
                    requested_time_range=requested_time_range,
                    response_payload=response_payload,
                )
                envelope_metadata = {
                    "source_batch_ref": source_envelope["source_batch_ref"],
                    "extraction_run_ref": source_envelope["extraction_run_ref"],
                    "source_envelope_version": source_envelope["envelope_version"],
                    "retrieved_at_utc": source_envelope["retrieved_at_utc"],
                    "response_content_sha256": source_envelope[
                        "response_content_sha256"
                    ],
                    "retrieval_mode": source_envelope["retrieval_mode"],
                    "source_envelope_json": json.dumps(
                        source_envelope,
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                }

                for measurement in measurements:
                    record = normalize_openaq_measurement(
                        measurement=measurement,
                        location=location,
                        sensor=sensor,
                        governorate=governorate,
                    )
                    errors = get_validation_errors(record)
                    if errors:
                        logger.warning(
                            "Skipping invalid historical PM2.5 record | sensor_id=%s errors=%s",
                            sensor.get("id"),
                            errors,
                        )
                        continue

                    record["metadata"]["ingestion_mode"] = "historical_backfill"
                    record["metadata"].update(
                        {
                            key: json.dumps(value, ensure_ascii=False, sort_keys=True)
                            if isinstance(value, (dict, list))
                            else str(value)
                            for key, value in batch_metadata.items()
                            if value is not None
                        }
                    )
                    record["metadata"].update(envelope_metadata)
                    record["metadata"].update(
                        {
                            "location_coordinate_qa_json": json.dumps(
                                coordinate_quality, ensure_ascii=False, sort_keys=True
                            ),
                            "location_coordinate_qa_status": coordinate_quality[
                                "status"
                            ],
                            "location_coordinate_axis_swap_suspected": str(
                                coordinate_quality["status"]
                                == "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
                            ),
                            "location_coordinate_label_distance_km": str(
                                coordinate_quality[
                                    "declared_governorate_centroid_distance_km"
                                ]
                            )
                            if coordinate_quality[
                                "declared_governorate_centroid_distance_km"
                            ]
                            is not None
                            else "",
                            "location_coordinate_reversed_label_distance_km": str(
                                coordinate_quality[
                                    "reversed_axis_declared_centroid_distance_km"
                                ]
                            )
                            if coordinate_quality[
                                "reversed_axis_declared_centroid_distance_km"
                            ]
                            is not None
                            else "",
                        }
                    )
                    records.append(record)
                    sensor_records += 1

                cursor = window_end + timedelta(seconds=1)

            logger.info(
                "Historical PM2.5 sensor collected | sensor_id=%s records=%s",
                sensor.get("id"),
                sensor_records,
            )

    return records, sensors_seen, skipped_sensors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    output_group = parser.add_mutually_exclusive_group()
    output_group.add_argument(
        "--publish",
        action="store_true",
        help="Publish recent records to Kafka (requires --recent-days).",
    )
    output_group.add_argument(
        "--export-jsonl",
        type=Path,
        help="Export validated normalized records to a JSONL file for offline backfill.",
    )
    parser.add_argument(
        "--recent-days",
        type=int,
        default=None,
        help="Limit collection to the most recent N days per sensor.",
    )
    parser.add_argument(
        "--extraction-run-ref",
        default=None,
        help=(
            "Stable extraction occurrence reference. Reuse this value when "
            "resuming the same backfill after a process restart."
        ),
    )
    args = parser.parse_args()
    if args.recent_days is not None and args.recent_days <= 0:
        parser.error("--recent-days must be a positive integer")
    if args.publish and args.recent_days is None:
        parser.error(
            "--publish requires --recent-days to protect the streaming watermark. "
            "Use --export-jsonl for historical data."
        )

    client = OpenAQClient()
    producer = None
    try:
        extraction_run_ref = args.extraction_run_ref or (
            f"openaq_historical_backfill:{uuid.uuid4()}"
        )
        records, sensors_seen, skipped_sensors = collect_historical_pm25(
            client,
            recent_days=args.recent_days,
            extraction_run_ref=extraction_run_ref,
        )
        print(
            {
                "extraction_run_ref": extraction_run_ref,
                "target_parameter": TARGET_PARAMETER,
                "sensors_seen": sensors_seen,
                "sensors_skipped": skipped_sensors,
                "valid_records": len(records),
                "publish_enabled": args.publish,
                "export_enabled": args.export_jsonl is not None,
            }
        )

        if args.export_jsonl is not None:
            args.export_jsonl.parent.mkdir(parents=True, exist_ok=True)
            with args.export_jsonl.open("w", encoding="utf-8") as output:
                for record in records:
                    output.write(json.dumps(record, ensure_ascii=False) + "\n")
            print({"exported": len(records), "path": str(args.export_jsonl)})
            return

        if not args.publish or not records:
            return

        producer = KafkaProducerClient()
        result = OpenAQPublisher(producer_client=producer).publish(records)
        print(
            {
                "published": result["sent"],
                "failed": result["failed"],
                "success_rate": result["success_rate"],
            }
        )
        if result["failed"]:
            raise RuntimeError(
                f"Historical backfill failed to publish {result['failed']} records."
            )
    finally:
        client.close()
        if producer is not None:
            producer.close()


if __name__ == "__main__":
    main()
