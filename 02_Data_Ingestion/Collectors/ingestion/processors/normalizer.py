import json
from datetime import datetime, timezone

from ingestion.config.governorates import GOVERNORATES
from ingestion.config.settings import settings
from ingestion.processors.schema import create_record
from ingestion.utils.time_contract import to_reporting_timezone


def _normalize_utc_timestamp(value):
    """Return an ISO-8601 UTC instant; naive Open-Meteo times are UTC by contract."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Open-Meteo timestamp must be a non-empty ISO-8601 string.")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid Open-Meteo timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    else:
        parsed = parsed.astimezone(timezone.utc)
    return parsed.isoformat(timespec="seconds").replace("+00:00", "Z")


def _normalize_explicit_utc_timestamp(value):
    """Require an authoritative timezone-aware UTC instant from OpenAQ."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("OpenAQ measurement is missing authoritative datetime.utc.")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid OpenAQ datetime.utc: {value!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0:
        raise ValueError(
            "OpenAQ datetime.utc must include an explicit zero UTC offset."
        )
    return (
        parsed.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def normalize_openaq_measurement(measurement, location, sensor, governorate=None):
    """
    Normalize both OpenAQ historical and latest measurements
    into the unified data schema.
    """

    coordinates = measurement.get("coordinates") or location.get("coordinates") or {}

    parameter = measurement.get("parameter") or sensor.get("parameter") or {}

    # Support historical and latest API response formats.
    period = measurement.get("period") or {}

    datetime_from = period.get("datetimeFrom") or {}

    datetime_info = measurement.get("datetime") or datetime_from or {}

    datetime_to = period.get("datetimeTo") or {}

    coverage = measurement.get("coverage") or {}

    flag_info = measurement.get("flagInfo") or {}

    value = measurement.get("value")

    data = {
        "pollutant": parameter.get("name"),
        "value": value,
        "unit": parameter.get("units"),
    }

    event_time_utc = _normalize_explicit_utc_timestamp(datetime_info.get("utc"))
    event_time_cairo = to_reporting_timezone(
        event_time_utc, settings.TIMEZONE
    ).isoformat(timespec="seconds")

    metadata = {
        "event_time_cairo": event_time_cairo,
        "reporting_timezone": settings.TIMEZONE,
        "location_id": location.get("id"),
        "location_name": location.get("name"),
        "locality": location.get("locality"),
        "location_timezone": location.get("timezone"),
        "location_is_monitor": location.get("isMonitor"),
        "location_is_mobile": location.get("isMobile"),
        "location_provider_json": json.dumps(
            location.get("provider"), ensure_ascii=False, sort_keys=True
        )
        if location.get("provider") is not None
        else None,
        "location_owner_json": json.dumps(
            location.get("owner"), ensure_ascii=False, sort_keys=True
        )
        if location.get("owner") is not None
        else None,
        "location_licenses_json": json.dumps(
            location.get("licenses"), ensure_ascii=False, sort_keys=True
        )
        if location.get("licenses") is not None
        else None,
        "sensor_id": sensor.get("id"),
        "sensor_name": sensor.get("name"),
        "sensor_parameter_id": (sensor.get("parameter") or {}).get("id"),
        "sensor_parameter_display_name": (sensor.get("parameter") or {}).get(
            "displayName"
        ),
        "sensor_parameter_units": (sensor.get("parameter") or {}).get("units"),
        "sensor_latest_datetime_json": json.dumps(
            sensor.get("datetimeLast"), ensure_ascii=False, sort_keys=True
        )
        if sensor.get("datetimeLast") is not None
        else None,
        "datetime_local": datetime_info.get("local"),
        "datetime_to": datetime_to.get("utc"),
        "interval": period.get("interval"),
        "has_flags": flag_info.get("hasFlags"),
        "coverage_percent": coverage.get("percentCoverage"),
        "measurement_source": (
            "latest" if measurement.get("datetime") else "historical"
        ),
    }

    governorate_ar = None

    if governorate in GOVERNORATES:
        governorate_ar = GOVERNORATES[governorate]["name_ar"]

    return create_record(
        source="openaq",
        latitude=coordinates.get("latitude"),
        longitude=coordinates.get("longitude"),
        timestamp=event_time_utc,
        governorate=governorate,
        governorate_ar=governorate_ar,
        data=data,
        metadata=metadata,
    )


def normalize_meteo_records(record):
    """
    Convert Open-Meteo hourly arrays
    into individual timestamp records.
    """

    hourly = record.get("data", {}).get("hourly", {})

    timestamps = hourly.get("time", [])

    if not isinstance(timestamps, list):
        return []

    results = []

    for index, timestamp in enumerate(timestamps):
        hourly_data = {}

        for variable, values in hourly.items():
            if variable == "time":
                continue

            if not isinstance(values, list):
                continue

            if index >= len(values):
                continue

            value = values[index]

            if value is not None:
                hourly_data[variable] = value

        if not hourly_data:
            continue

        response = record.get("data", {})
        hourly_units = response.get("hourly_units")
        returned_times = response.get("hourly", {}).get("time", [])
        observed_intervals = []
        if isinstance(returned_times, list) and len(returned_times) >= 2:
            parsed_times = [
                datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                for value in returned_times
            ]
            observed_intervals = sorted(
                {
                    int((right - left).total_seconds())
                    for left, right in zip(parsed_times, parsed_times[1:])
                }
            )
        interval_seconds = observed_intervals[0] if observed_intervals else None
        model_metadata = record.get("provider_model_metadata") or {}
        # Latest-model metadata is retrieved separately from the forecast
        # response. It must not be used to infer the native cadence of this
        # exact payload unless the provider explicitly binds it to the response.
        metadata_binding_status = model_metadata.get("metadata_binding_status")
        native_interval = (
            model_metadata.get("native_model_interval_seconds")
            if metadata_binding_status == "bound_to_response"
            else None
        )
        if interval_seconds is None or native_interval is None:
            interpolation_semantics = "unknown"
        elif native_interval > interval_seconds:
            interpolation_semantics = "provider_interpolated"
        elif native_interval == interval_seconds:
            interpolation_semantics = "native_cadence"
        else:
            interpolation_semantics = "provider_resampled_or_mixed"
        event_time_utc = _normalize_utc_timestamp(timestamp)
        event_time_cairo = to_reporting_timezone(
            event_time_utc, settings.TIMEZONE
        ).isoformat(timespec="seconds")

        metadata = {
            "event_time_cairo": event_time_cairo,
            "reporting_timezone": settings.TIMEZONE,
            "provider_name": "Open-Meteo",
            "requested_latitude": str(record.get("latitude")),
            "requested_longitude": str(record.get("longitude")),
            "requested_domain": record.get("requested_domain"),
            "requested_forecast_days": str(record.get("requested_forecast_days"))
            if record.get("requested_forecast_days") is not None
            else None,
            "returned_time_step_seconds": str(interval_seconds)
            if interval_seconds is not None
            else None,
            "returned_time_step_intervals_seconds_json": json.dumps(observed_intervals),
            "returned_time_step_method": "all_adjacent_returned_hourly_timestamps",
            "interpolation_semantics": interpolation_semantics,
            "returned_hourly_fields_json": json.dumps(
                sorted(response.get("hourly", {}).keys()), ensure_ascii=False
            )
            if isinstance(response.get("hourly"), dict)
            else None,
            "returned_grid_latitude": str(response.get("latitude"))
            if response.get("latitude") is not None
            else None,
            "returned_grid_longitude": str(response.get("longitude"))
            if response.get("longitude") is not None
            else None,
            "returned_grid_elevation_m": str(response.get("elevation"))
            if response.get("elevation") is not None
            else None,
            "generationtime_ms": str(response.get("generationtime_ms"))
            if response.get("generationtime_ms") is not None
            else None,
            "provider_utc_offset_seconds": str(response.get("utc_offset_seconds"))
            if response.get("utc_offset_seconds") is not None
            else None,
            "provider_timezone": response.get("timezone"),
            "provider_timezone_abbreviation": response.get("timezone_abbreviation"),
            "provider_model": (
                model_metadata.get("provider_model_code") or response.get("model")
            ),
            "provider_model_metadata_status": model_metadata.get(
                "metadata_status", "not_requested"
            ),
            "provider_model_metadata_binding_status": model_metadata.get(
                "metadata_binding_status", "not_requested"
            ),
            "provider_model_metadata_observed_at_utc": model_metadata.get(
                "metadata_observed_at_utc"
            ),
            "provider_run_initialisation_utc": model_metadata.get(
                "provider_run_initialisation_utc"
            ),
            "provider_run_available_at_utc": model_metadata.get(
                "provider_run_available_at_utc"
            ),
            "native_model_interval_seconds": (
                str(model_metadata["native_model_interval_seconds"])
                if model_metadata.get("native_model_interval_seconds") is not None
                else None
            ),
            "provider_update_interval_seconds": (
                str(model_metadata["provider_update_interval_seconds"])
                if model_metadata.get("provider_update_interval_seconds") is not None
                else None
            ),
            "provider_data_end_time_utc": model_metadata.get(
                "provider_data_end_time_utc"
            ),
            "provider_model_metadata_source": model_metadata.get("metadata_source_url"),
            "hourly_units_json": json.dumps(
                hourly_units, ensure_ascii=False, sort_keys=True
            )
            if isinstance(hourly_units, dict)
            else None,
            "provider_metadata_capture_version": "2",
        }
        if record.get("source") == "open_meteo_air_quality" and any(
            key.startswith("us_aqi") for key in hourly_data
        ):
            # Version the enriched AQI payload once so stateful Silver
            # deduplication can admit AQI fields added to an existing hourly
            # timestamp without replaying the older pollutant measurements.
            metadata["aqi_payload_version"] = "1"

        normalized = create_record(
            source=record.get("source"),
            latitude=record.get("latitude"),
            longitude=record.get("longitude"),
            timestamp=event_time_utc,
            governorate=record.get("governorate"),
            governorate_ar=record.get("governorate_ar"),
            data=hourly_data,
            metadata=metadata,
        )

        results.append(normalized)

    return results
