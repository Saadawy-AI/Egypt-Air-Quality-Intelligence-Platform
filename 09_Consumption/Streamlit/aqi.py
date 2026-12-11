"""AQI category helpers for the project's US EPA AQI presentation.

The numeric hourly AQI is supplied by Open-Meteo's CAMS model endpoint.
These helpers only classify the supplied index; they do not recalculate it
from instantaneous pollutant concentrations.
"""

from __future__ import annotations

from math import isfinite


def _valid_aqi(value: object) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not isfinite(number) or number < 0:
        return None
    return int(round(number))


def classify_us_epa_aqi(value: object) -> str:
    """Return the official six-band US EPA AQI category."""
    aqi = _valid_aqi(value)
    if aqi is None:
        return "Unavailable"
    if aqi <= 50:
        return "Good"
    if aqi <= 100:
        return "Moderate"
    if aqi <= 150:
        return "Unhealthy for Sensitive Groups"
    if aqi <= 200:
        return "Unhealthy"
    if aqi <= 300:
        return "Very Unhealthy"
    return "Hazardous"


def classify_project_aqi(value: object) -> str:
    """Map official US EPA bands to the platform's four display labels.

    Good -> Suitable; Moderate -> Moderate;
    USG + Unhealthy -> Dangerous;
    Very Unhealthy + Hazardous -> Very Dangerous.
    """
    aqi = _valid_aqi(value)
    if aqi is None:
        return "Unavailable"
    if aqi <= 50:
        return "Suitable"
    if aqi <= 100:
        return "Moderate"
    if aqi <= 200:
        return "Dangerous"
    return "Very Dangerous"
