import json
import re
from datetime import datetime
from math import asin, cos, radians, sin, sqrt
from uuid import uuid4

from ingestion.config.governorates import GOVERNORATES
from ingestion.processors.normalizer import normalize_openaq_measurement

from ingestion.processors.validator import get_validation_errors

from ingestion.utils.logger import get_logger
from ingestion.utils.openaq_coordinate_quality import (
    assess_openaq_location_coordinates,
)
from ingestion.utils.source_batch import build_source_batch_metadata
from ingestion.utils.source_envelope import (
    build_source_envelope,
    derive_source_batch_ref,
)


logger = get_logger("OpenAQPipeline")


def _response_batches_cover_records(response_batches, record_count):
    """Fail closed unless each API record is covered by one valid response page."""
    if not isinstance(response_batches, list) or not response_batches:
        return False
    coverage = [0] * record_count
    for item in response_batches:
        if not isinstance(item, dict):
            return False
        if item.get("binding_status") != "bound_to_exact_http_response":
            return False
        received_at = item.get("response_received_at_utc")
        digest = item.get("response_body_sha256")
        if not isinstance(received_at, str):
            return False
        try:
            parsed_received_at = datetime.fromisoformat(
                received_at.strip().replace("Z", "+00:00")
            )
        except ValueError:
            return False
        if parsed_received_at.tzinfo is None or parsed_received_at.utcoffset() is None:
            return False
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            return False
        status = item.get("http_status")
        if status is not None and (
            isinstance(status, bool)
            or not isinstance(status, int)
            or not 200 <= status < 300
        ):
            return False
        start = item.get("record_start")
        end = item.get("record_end")
        if (
            isinstance(start, bool)
            or not isinstance(start, int)
            or isinstance(end, bool)
            or not isinstance(end, int)
            or start < 0
            or end < start
            or end > record_count
        ):
            return False
        for index in range(start, end):
            coverage[index] += 1
    return all(count == 1 for count in coverage)


def _governorate_for_location(location):
    """Resolve OpenAQ administrative labels, then fall back to nearest Egyptian governorate centroid.

    The coordinate fallback is deliberately bounded to avoid assigning distant
    or out-of-country stations to an unrelated governorate.
    """
    for key in ("governorate", "admin", "city", "locality", "name"):
        value = location.get(key)
        if not isinstance(value, str) or not value.strip():
            continue
        candidate = value.strip()
        for governorate in GOVERNORATES:
            if candidate.casefold() == governorate.casefold():
                return governorate

    coordinates = location.get("coordinates") or {}
    latitude = coordinates.get("latitude")
    longitude = coordinates.get("longitude")
    if latitude is None or longitude is None:
        return None
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return None
    if not (21.5 <= latitude <= 32.2 and 24.5 <= longitude <= 37.0):
        return None

    def distance_km(target_latitude, target_longitude):
        lat1, lat2 = radians(latitude), radians(target_latitude)
        delta_lat = lat2 - lat1
        delta_lon = radians(target_longitude - longitude)
        haversine = (
            sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
        )
        return 6371.0 * 2 * asin(sqrt(haversine))

    governorate, distance = min(
        [
            (
                name,
                distance_km(details["latitude"], details["longitude"]),
            )
            for name, details in GOVERNORATES.items()
        ],
        key=lambda item: item[1],
    )
    if distance > 80:
        logger.warning(
            "OpenAQ location could not be assigned confidently | location_id=%s distance_km=%.1f",
            location.get("id"),
            distance,
        )
        return None
    logger.info(
        "Resolved OpenAQ governorate from coordinates | location_id=%s governorate=%s distance_km=%.1f",
        location.get("id"),
        governorate,
        distance,
    )
    return governorate


def fetch_normalized_latest_records(client, locations, extraction_run_ref=None):
    """
    Fetch latest OpenAQ measurements, match them
    with sensors, normalize and validate records.

    Each location is processed independently.
    A failure in one location will not stop others.
    """

    valid_records = []
    rejected_records = []
    total_measurements = 0
    extraction_run_ref = extraction_run_ref or uuid4().hex

    for location_index, location in enumerate(locations):
        location_id = location.get("id")

        if location_id is None:
            logger.warning("Skipping location without ID: %s", location.get("name"))
            continue

        logger.info("Processing OpenAQ location: %s", location_id)

        try:
            governorate = _governorate_for_location(location)
            coordinate_quality = assess_openaq_location_coordinates(
                location, governorate
            )
            if governorate is None:
                logger.warning(
                    "OpenAQ location has no resolvable governorate | location_id=%s name=%s",
                    location_id,
                    location.get("name"),
                )

            # Fetch sensors.
            sensors = client.get_sensors(location_id)

            sensor_map = {
                sensor.get("id"): sensor
                for sensor in sensors
                if sensor.get("id") is not None
            }
            sensor_index_by_id = {
                sensor.get("id"): index
                for index, sensor in enumerate(sensors)
                if sensor.get("id") is not None
            }

            # Fetch latest measurements.
            measurements = client.get_latest_measurements(location_id)
            endpoint = f"/locations/{location_id}/latest"
            response_batch_reader = getattr(client, "get_response_batches", None)
            sensor_response_batches = (
                response_batch_reader(f"/locations/{location_id}/sensors")
                if callable(response_batch_reader)
                else []
            )
            measurement_response_batches = (
                response_batch_reader(endpoint)
                if callable(response_batch_reader)
                else []
            )
            if not _response_batches_cover_records(
                sensor_response_batches, len(sensors)
            ) or not _response_batches_cover_records(
                measurement_response_batches, len(measurements)
            ):
                rejected_records.append(
                    {
                        "location": location,
                        "errors": [
                            "Missing, incomplete, or invalid exact HTTP response lineage "
                            "for OpenAQ sensor/measurement pages"
                        ],
                    }
                )
                continue
            all_location_response_batches = (
                response_batch_reader("/locations")
                if callable(response_batch_reader)
                else []
            )
            if not _response_batches_cover_records(
                all_location_response_batches, len(locations)
            ):
                rejected_records.append(
                    {
                        "location": location,
                        "errors": [
                            "Missing, incomplete, or invalid exact HTTP response lineage "
                            "for OpenAQ location metadata pages"
                        ],
                    }
                )
                continue
            location_response = next(
                (
                    item
                    for item in all_location_response_batches
                    if item.get("record_start", 0)
                    <= location_index
                    < item.get("record_end", 0)
                ),
                None,
            )
            measurement_retrieval_times = [
                item.get("response_received_at_utc")
                for item in measurement_response_batches
                if item.get("response_received_at_utc")
            ]
            retrieved_at = (
                datetime.fromisoformat(
                    max(measurement_retrieval_times).replace("Z", "+00:00")
                )
                if measurement_retrieval_times
                else None
            )
            # The normalized measurement depends on both the latest-measurement
            # response and the location's sensor catalogue. Record the complete
            # extraction scope, including the client's pagination contract.
            page_size = getattr(client, "limit", None)
            request_parameters = {
                "location_id": location_id,
                "pagination": "all_pages",
                "page_size": page_size,
                "sensor_metadata_endpoint": f"/locations/{location_id}/sensors",
                "sensor_metadata_pagination": "all_pages",
                "sensor_metadata_page_size": page_size,
            }
            batch_metadata = build_source_batch_metadata(
                source_code="openaq",
                dataset="openaq_measurements",
                retrieval_mode="latest",
                endpoint=endpoint,
                request_parameters=request_parameters,
                requested_time_range=None,
                response_payload=measurements,
                retrieved_at_utc=retrieved_at,
            )
            source_batch_ref = derive_source_batch_ref(
                extraction_run_ref=extraction_run_ref,
                source_code="openaq",
                dataset="openaq_measurements",
                endpoint=endpoint,
                retrieval_mode="latest",
                request_parameters=request_parameters,
            )
            source_envelope = build_source_envelope(
                source_code="openaq",
                dataset="openaq_measurements",
                source_batch_ref=source_batch_ref,
                extraction_run_ref=extraction_run_ref,
                retrieved_at_utc=batch_metadata["retrieval_timestamp_utc"],
                retrieval_mode="latest",
                endpoint=endpoint,
                request_parameters=request_parameters,
                # Include every provider response that affects normalization:
                # location coordinates/labels, sensor definitions and values.
                response_payload={
                    "location": location,
                    "sensors": sensors,
                    "measurements": measurements,
                },
            )
            envelope_metadata = {
                "source_batch_ref": source_envelope["source_batch_ref"],
                "extraction_run_ref": source_envelope["extraction_run_ref"],
                "source_envelope_version": source_envelope["envelope_version"],
                "retrieved_at_utc": source_envelope["retrieved_at_utc"],
                "response_content_sha256": source_envelope["response_content_sha256"],
                "retrieval_mode": source_envelope["retrieval_mode"],
                "source_envelope_json": json.dumps(
                    source_envelope,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ),
            }

            logger.info(
                "Location %s: sensors=%s measurements=%s",
                location_id,
                len(sensor_map),
                len(measurements),
            )

            for measurement_index, measurement in enumerate(measurements):
                total_measurements += 1

                sensor_id = measurement.get("sensorsId")
                sensor = sensor_map.get(sensor_id)

                if sensor is None:
                    logger.warning(
                        "Unknown sensor reference | location=%s sensor=%s",
                        location_id,
                        sensor_id,
                    )

                    rejected_records.append(
                        {
                            "measurement": measurement,
                            "errors": [f"Unknown sensor reference: {sensor_id}"],
                        }
                    )
                    continue

                try:
                    record = normalize_openaq_measurement(
                        measurement=measurement,
                        location=location,
                        sensor=sensor,
                        governorate=governorate,
                    )
                    measurement_response = next(
                        (
                            item
                            for item in measurement_response_batches
                            if item.get("record_start", 0)
                            <= measurement_index
                            < item.get("record_end", 0)
                        ),
                        None,
                    )
                    sensor_index = sensor_index_by_id.get(sensor_id)
                    sensor_response = next(
                        (
                            item
                            for item in sensor_response_batches
                            if sensor_index is not None
                            and item.get("record_start", 0)
                            <= sensor_index
                            < item.get("record_end", 0)
                        ),
                        None,
                    )
                    response_lineage = {
                        "schema_version": "1.0",
                        "measurement_response": measurement_response,
                        "sensor_metadata_responses": [sensor_response]
                        if sensor_response
                        else [],
                        "location_metadata_responses": [location_response]
                        if location_response
                        else [],
                        "provider_availability_verified": False,
                        "availability_status": (
                            "retrieval_observed_provider_availability_unverified"
                            if measurement_response
                            else "exact_measurement_response_evidence_missing"
                        ),
                    }
                    if measurement_response:
                        response_lineage["retrieved_at_utc"] = measurement_response.get(
                            "response_received_at_utc"
                        )
                        response_lineage["raw_response_body_sha256"] = (
                            measurement_response.get("response_body_sha256")
                        )
                    record.setdefault("metadata", {}).update(
                        {
                            key: json.dumps(value, ensure_ascii=False, sort_keys=True)
                            if isinstance(value, (dict, list))
                            else str(value)
                            for key, value in {
                                **batch_metadata,
                                **envelope_metadata,
                                "source_response_lineage_json": response_lineage,
                                "provider_availability_verified": False,
                                "http_response_body_sha256": (
                                    measurement_response.get("response_body_sha256")
                                    if measurement_response
                                    else None
                                ),
                                "http_response_received_at_utc": (
                                    measurement_response.get("response_received_at_utc")
                                    if measurement_response
                                    else None
                                ),
                                "location_coordinate_qa_json": coordinate_quality,
                                "location_coordinate_qa_status": coordinate_quality[
                                    "status"
                                ],
                                "location_coordinate_axis_swap_suspected": (
                                    coordinate_quality["status"]
                                    == "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
                                ),
                                "location_coordinate_label_distance_km": (
                                    coordinate_quality[
                                        "declared_governorate_centroid_distance_km"
                                    ]
                                ),
                                "location_coordinate_reversed_label_distance_km": (
                                    coordinate_quality[
                                        "reversed_axis_declared_centroid_distance_km"
                                    ]
                                ),
                            }.items()
                            if value is not None
                        }
                    )

                    errors = get_validation_errors(record)

                    if errors:
                        logger.warning(
                            "Invalid OpenAQ record | location=%s sensor=%s errors=%s",
                            location_id,
                            sensor_id,
                            errors,
                        )

                        rejected_records.append(
                            {"measurement": measurement, "errors": errors}
                        )
                        continue

                    valid_records.append(record)

                except Exception as exc:
                    logger.exception(
                        "Measurement processing failed | location=%s sensor=%s",
                        location_id,
                        sensor_id,
                    )

                    rejected_records.append(
                        {
                            "measurement": measurement,
                            "errors": [f"Processing failed: {str(exc)}"],
                        }
                    )

        except Exception as exc:
            logger.exception(
                "OpenAQ location processing failed | location=%s", location_id
            )

            rejected_records.append(
                {
                    "location": location,
                    "errors": [f"Location processing failed: {str(exc)}"],
                }
            )

            continue

    logger.info(
        "OpenAQ processing completed | total=%s valid=%s rejected=%s",
        total_measurements,
        len(valid_records),
        len(rejected_records),
    )

    return valid_records, rejected_records
