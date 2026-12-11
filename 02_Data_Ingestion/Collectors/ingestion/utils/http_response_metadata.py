"""Capture non-sensitive metadata bound to one exact HTTP response."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit, urlunsplit

SAFE_RESPONSE_HEADERS = {
    "date",
    "content-type",
    "content-length",
    "etag",
    "last-modified",
    "x-request-id",
    "x-openmeteo-api-version",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def response_url_without_query(response: Any) -> str | None:
    raw_url = getattr(response, "url", None)
    if not raw_url:
        request = getattr(response, "request", None)
        raw_url = getattr(request, "url", None)
    if not isinstance(raw_url, str) or not raw_url:
        return None
    parsed = urlsplit(raw_url)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def capture_http_response_metadata(
    response: Any,
    *,
    request_started_at_utc: str,
    response_received_at_utc: str,
) -> dict[str, Any]:
    """Bind status, timing, URL path and allowlisted headers to this response."""
    headers = getattr(response, "headers", {}) or {}
    if not isinstance(headers, Mapping):
        headers = {}
    raw_body = getattr(response, "content", None)
    if isinstance(raw_body, bytes):
        response_body_sha256 = hashlib.sha256(raw_body).hexdigest()
        response_body_bytes = len(raw_body)
    else:
        response_body_sha256 = None
        response_body_bytes = None
    safe_headers = {
        str(key).lower(): str(value)
        for key, value in headers.items()
        if str(key).lower() in SAFE_RESPONSE_HEADERS
    }
    return {
        "metadata_schema_version": "1.0",
        "binding_status": "bound_to_exact_http_response",
        "request_started_at_utc": request_started_at_utc,
        "response_received_at_utc": response_received_at_utc,
        "http_status": getattr(response, "status_code", None),
        "response_url_origin_path": response_url_without_query(response),
        "response_body_sha256": response_body_sha256,
        "response_body_bytes": response_body_bytes,
        "response_headers_allowlisted": safe_headers,
    }
