"""Source-time contracts for external observations and reporting projections."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def validate_open_meteo_utc_response(payload):
    """Reject responses that do not honor the explicitly requested UTC timeline.

    Open-Meteo may label its zero-offset UTC timezone as either GMT or UTC.
    Do not infer UTC from a naive timestamp without this response metadata.
    """
    if not isinstance(payload, dict):
        raise ValueError("Open-Meteo response must be a JSON object.")

    timezone_name = payload.get("timezone")
    if not isinstance(timezone_name, str) or timezone_name.upper() not in {
        "UTC",
        "GMT",
    }:
        raise ValueError(
            f"Open-Meteo returned unexpected timezone metadata: {timezone_name!r}"
        )

    offset = payload.get("utc_offset_seconds")
    if isinstance(offset, bool) or not isinstance(offset, (int, float)) or offset != 0:
        raise ValueError(
            f"Open-Meteo returned non-zero or missing UTC offset: {offset!r}"
        )

    hourly = payload.get("hourly")
    if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
        raise ValueError("Open-Meteo response is missing the hourly time array.")

    return payload


def to_reporting_timezone(value, timezone_name="Africa/Cairo"):
    """Project an aware UTC instant into an IANA reporting timezone.

    This is a presentation/reporting projection only. The canonical event
    timestamp must remain UTC in storage and downstream event processing.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Reporting conversion requires a non-empty ISO-8601 instant.")
    try:
        instant = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid event timestamp: {value!r}") from exc

    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Reporting conversion requires an explicit timezone offset.")

    try:
        reporting_zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, TypeError) as exc:
        raise ValueError(f"Unknown IANA reporting timezone: {timezone_name!r}") from exc

    return instant.astimezone(timezone.utc).astimezone(reporting_zone)
