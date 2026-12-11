import json
import os
from datetime import datetime, timezone

from ingestion.processors.normalizer import normalize_meteo_records

from ingestion.processors.validator import get_validation_errors

from ingestion.utils.logger import get_logger
from ingestion.sources import SOURCE_REGISTRY
from ingestion.utils.source_envelope import (
    build_source_envelope,
    derive_source_batch_ref,
)


logger = get_logger("OpenMeteoPipeline")


def write_snapshot(source_record, archive_root, extraction_run_ref):
    """Write an immutable forecast snapshot using the ingestion-runtime module."""
    from ingestion.utils.forecast_vintage_archive import (
        write_snapshot as archive_write_snapshot,
    )

    return archive_write_snapshot(source_record, archive_root, extraction_run_ref)


def process_meteo_records(source_records, extraction_run_ref=None):
    """
    Normalize and validate Open-Meteo source records.

    Args:
        source_records: Raw records returned by Open-Meteo clients.

    Returns:
        valid_records: List of validated normalized records.
        rejected_records: List of rejected records with errors.
    """

    valid_records = []
    rejected_records = []

    total_records = 0

    for source_record in source_records:
        source = source_record.get("source")

        logger.info(
            "Processing Open-Meteo source: %s | governorate=%s",
            source,
            source_record.get("governorate"),
        )

        try:
            if os.getenv(
                "EAQI_FORECAST_VINTAGE_ARCHIVE_ENABLED", "false"
            ).strip().lower() in {"1", "true", "yes"}:
                archive_root = os.getenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ROOT")
                if not archive_root:
                    raise ValueError(
                        "EAQI_FORECAST_VINTAGE_ARCHIVE_ROOT is required when forecast-vintage archiving is enabled"
                    )
                if not extraction_run_ref:
                    raise ValueError(
                        "extraction_run_ref is required when forecast-vintage archiving is enabled"
                    )
                write_snapshot(source_record, archive_root, extraction_run_ref)

            normalized_records = normalize_meteo_records(source_record)
            if extraction_run_ref:
                source_definition = SOURCE_REGISTRY[source]
                endpoint = source_record.get("endpoint") or (
                    "/v1/air-quality"
                    if source == "open_meteo_air_quality"
                    else "/v1/forecast"
                )
                request_parameters = source_record.get("request_parameters") or {
                    "latitude": source_record.get("latitude"),
                    "longitude": source_record.get("longitude"),
                    "forecast_days": source_record.get("requested_forecast_days"),
                    "domain": source_record.get("requested_domain"),
                }
                retrieved_at_utc = source_record.get(
                    "retrieved_at_utc"
                ) or datetime.now(timezone.utc)
                source_batch_ref = derive_source_batch_ref(
                    extraction_run_ref=extraction_run_ref,
                    source_code=source,
                    dataset=source_definition["dataset"],
                    endpoint=endpoint,
                    retrieval_mode="forecast",
                    request_parameters=request_parameters,
                )
                envelope = build_source_envelope(
                    source_code=source,
                    dataset=source_definition["dataset"],
                    source_batch_ref=source_batch_ref,
                    extraction_run_ref=extraction_run_ref,
                    retrieved_at_utc=retrieved_at_utc,
                    retrieval_mode="forecast",
                    endpoint=endpoint,
                    request_parameters=request_parameters,
                    response_payload=source_record.get("data"),
                )
                envelope_metadata = {
                    "source_batch_ref": envelope["source_batch_ref"],
                    "extraction_run_ref": envelope["extraction_run_ref"],
                    "source_envelope_version": envelope["envelope_version"],
                    "retrieved_at_utc": envelope["retrieved_at_utc"],
                    "response_content_sha256": envelope["response_content_sha256"],
                    "retrieval_mode": envelope["retrieval_mode"],
                    "http_response_metadata": (
                        dict(source_record.get("response_metadata"))
                        if isinstance(source_record.get("response_metadata"), dict)
                        else {}
                    ),
                    "provider_model_metadata_observed": (
                        dict(source_record.get("provider_model_metadata"))
                        if isinstance(
                            source_record.get("provider_model_metadata"), dict
                        )
                        else {}
                    ),
                    "source_envelope_json": json.dumps(
                        envelope,
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                }
                for normalized in normalized_records:
                    normalized.setdefault("metadata", {}).update(envelope_metadata)

        except Exception as exc:
            logger.exception("Open-Meteo normalization failed | source=%s", source)

            rejected_records.append(
                {
                    "source_record": source_record,
                    "errors": [f"Normalization failed: {str(exc)}"],
                }
            )

            continue

        for record in normalized_records:
            total_records += 1

            errors = get_validation_errors(record)

            if errors:
                logger.warning(
                    "Invalid Open-Meteo record | source=%s governorate=%s errors=%s",
                    source,
                    record.get("governorate"),
                    errors,
                )

                rejected_records.append({"record": record, "errors": errors})

                continue

            valid_records.append(record)

    logger.info(
        "Open-Meteo processing completed | total=%s valid=%s rejected=%s",
        total_records,
        len(valid_records),
        len(rejected_records),
    )

    return valid_records, rejected_records


def fetch_normalized_meteo_records(
    air_quality_client,
    weather_client,
    extraction_run_ref=None,
):
    """
    Fetch Air Quality and Weather independently.

    Failure in one source will not stop the other source.

    Returns:
        valid_records, rejected_records
    """

    source_records = []
    fetch_failures = []

    # 1. Fetch Air Quality independently.
    try:
        air_quality_records = air_quality_client.get_all_governorates()

        source_records.extend(air_quality_records)

        logger.info("Fetched Air Quality records: %s", len(air_quality_records))

    except Exception as exc:
        logger.exception("Failed to fetch Open-Meteo Air Quality")

        fetch_failures.append(
            {
                "source": "open_meteo_air_quality",
                "errors": [f"Fetch failed: {str(exc)}"],
            }
        )

    # 2. Fetch Weather independently.
    try:
        weather_records = weather_client.get_all_governorates()

        source_records.extend(weather_records)

        logger.info("Fetched Weather records: %s", len(weather_records))

    except Exception as exc:
        logger.exception("Failed to fetch Open-Meteo Weather")

        fetch_failures.append(
            {"source": "open_meteo_weather", "errors": [f"Fetch failed: {str(exc)}"]}
        )

    # 3. Process all successfully fetched records.
    valid_records, rejected_records = process_meteo_records(
        source_records, extraction_run_ref=extraction_run_ref
    )

    if extraction_run_ref and os.getenv(
        "EAQI_FORECAST_VINTAGE_ARCHIVE_ENABLED", "false"
    ).strip().lower() in {"1", "true", "yes"}:
        archive_root = os.getenv("EAQI_FORECAST_VINTAGE_ARCHIVE_ROOT")
        if archive_root:
            from ingestion.utils.forecast_vintage_archive import (
                write_archive_manifest,
            )

            manifest_path = write_archive_manifest(archive_root, extraction_run_ref)
            logger.info("Forecast-vintage archive manifest written: %s", manifest_path)

    rejected_records.extend(fetch_failures)

    logger.info(
        "Open-Meteo ingestion summary | valid=%s rejected=%s fetch_failures=%s",
        len(valid_records),
        len(rejected_records),
        len(fetch_failures),
    )

    return valid_records, rejected_records
