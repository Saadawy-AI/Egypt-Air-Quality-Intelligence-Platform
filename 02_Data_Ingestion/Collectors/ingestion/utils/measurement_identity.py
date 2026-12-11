"""OpenAQ measurement identity and content fingerprint, version 1.

Identity answers "which source event is this?": source, sensor, metric and
UTC instant. The value is excluded so a correction surfaces as a conflict.

Fingerprint answers "what does it say?": value, unit, location and
coordinates. Location is compared here, not in the identity, so that a sensor
reported under different location metadata is flagged instead of accepted as
a new event. This assumes OpenAQ sensor IDs are globally unique.

Delivery and source-batch identities are separate concerns, not defined here.
"""

import hashlib
import json
import math
import unicodedata
from datetime import datetime, timezone

IDENTITY_VERSION = "m1"
FINGERPRINT_VERSION = "c1"


def _sha256(version, payload):
    text = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{version}-{hashlib.sha256(text.encode('utf-8')).hexdigest()}"


def _text(value, name):
    text = "" if value is None else unicodedata.normalize("NFC", str(value)).strip()
    if not text or text.lower() in ("none", "null"):
        raise ValueError(f"missing {name}")
    return text


def _number(value, name):
    if isinstance(value, bool):
        raise ValueError(f"invalid {name}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid {name}") from exc
    if not math.isfinite(number):
        raise ValueError(f"non-finite {name}")
    return number + 0.0  # folds -0.0 into 0.0


def _utc(value):
    if not isinstance(value, datetime):
        text = _text(value, "timestamp").replace("Z", "+00:00")
        value = datetime.fromisoformat(text)
        if value.tzinfo is None:
            raise ValueError("timestamp has no UTC offset")
    elif value.tzinfo is None:
        # Only the published event_time column arrives here; it is UTC.
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def identify(record, event_time=None):
    """Return (measurement_identity, content_fingerprint) or raise ValueError."""
    data = record.get("data") or {}
    metadata = record.get("metadata") or {}
    if record.get("source") != "openaq":
        raise ValueError("identity version m1 covers openaq only")
    identity = _sha256(
        IDENTITY_VERSION,
        {
            "source": "openaq",
            "sensor_id": _text(metadata.get("sensor_id"), "sensor_id"),
            "metric": _text(data.get("pollutant"), "pollutant").lower(),
            "event_time": _utc(event_time or record.get("timestamp")),
        },
    )
    value = _number(data.get("value"), "value")
    if value < 0:
        raise ValueError("negative value")
    location_id = metadata.get("location_id")
    latitude, longitude = record.get("latitude"), record.get("longitude")
    fingerprint = _sha256(
        FINGERPRINT_VERSION,
        {
            "value": value,
            "unit": _text(data.get("unit"), "unit"),
            "location_id": None if location_id is None else str(location_id),
            "latitude": None if latitude is None else _number(latitude, "latitude"),
            "longitude": None if longitude is None else _number(longitude, "longitude"),
        },
    )
    return identity, fingerprint
