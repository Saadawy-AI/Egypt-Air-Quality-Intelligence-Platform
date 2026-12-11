import base64
import requests
from datetime import datetime, timezone

from ingestion.config.settings import settings
from ingestion.config.governorates import GOVERNORATES
from ingestion.utils.logger import get_logger
from ingestion.utils.retry import retry
from ingestion.utils.time_contract import validate_open_meteo_utc_response
from ingestion.utils.http_response_metadata import (
    capture_http_response_metadata,
    utc_now_iso,
)


logger = get_logger("OpenMeteoWeather")


class OpenMeteoWeatherClient:
    def __init__(self):
        self.base_url = settings.OPEN_METEO_WEATHER_URL
        self.session = requests.Session()
        self._last_response_metadata = None
        self._last_raw_response_body_base64 = None

    @retry(
        max_retries=3,
        backoff_factor=2,
        exceptions=(requests.exceptions.ConnectionError, requests.exceptions.Timeout),
    )
    def _get(self, params):

        request_started_at_utc = utc_now_iso()
        response = self.session.get(
            self.base_url, params=params, timeout=settings.REQUEST_TIMEOUT
        )
        raw_body = getattr(response, "content", None)
        self._last_raw_response_body_base64 = (
            base64.b64encode(raw_body).decode("ascii")
            if isinstance(raw_body, bytes)
            else None
        )
        response_received_at_utc = utc_now_iso()
        self._last_response_metadata = capture_http_response_metadata(
            response,
            request_started_at_utc=request_started_at_utc,
            response_received_at_utc=response_received_at_utc,
        )

        if response.status_code == 429 or response.status_code >= 500:
            raise requests.exceptions.ConnectionError(
                f"Open-Meteo temporary error: {response.status_code}"
            )

        response.raise_for_status()
        return response.json()

    def get_governorate_weather(self, governorate):

        location = GOVERNORATES[governorate]
        params = {
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "hourly": ",".join(settings.OPEN_METEO_WEATHER_VARIABLES),
            # UTC is the canonical event-time contract; Cairo is reporting-only.
            "timezone": "UTC",
            "forecast_days": settings.OPEN_METEO_FORECAST_DAYS,
        }

        data = validate_open_meteo_utc_response(self._get(params))
        retrieved_at_utc = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        return {
            "source": "open_meteo_weather",
            "governorate": governorate,
            "governorate_ar": location["name_ar"],
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "requested_forecast_days": params.get("forecast_days"),
            "endpoint": self.base_url,
            "request_parameters": dict(params),
            "retrieved_at_utc": retrieved_at_utc,
            "response_metadata": dict(self._last_response_metadata or {}),
            "raw_response_body_base64": self._last_raw_response_body_base64,
            "provider_model_metadata": {
                "metadata_status": "not_provided_by_weather_client",
                "metadata_binding_status": "not_available",
                "provider_model_code": None,
                "provider_run_id": None,
                "provider_run_initialisation_utc": None,
                "provider_run_available_at_utc": None,
            },
            "data": data,
        }

    def get_all_governorates(self):

        results = []
        failures = []

        for governorate in GOVERNORATES:
            try:
                result = self.get_governorate_weather(governorate)
                results.append(result)

                logger.info("Weather fetched for %s", governorate)

            except requests.exceptions.RequestException as error:
                logger.exception("Failed to fetch weather for %s", governorate)
                failures.append(f"{governorate}: {error}")

        if failures:
            raise RuntimeError(
                "Open-Meteo Weather fetch failed for governorates: "
                + "; ".join(failures)
            )

        return results

    def close(self):
        self.session.close()
