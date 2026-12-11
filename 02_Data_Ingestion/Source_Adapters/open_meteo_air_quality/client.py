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


logger = get_logger("OpenMeteoAirQuality")


class OpenMeteoAirQualityClient:
    def __init__(self):
        self.base_url = settings.OPEN_METEO_BASE_URL
        self.session = requests.Session()
        self._model_metadata_loaded = False
        self._model_metadata = None
        self._last_response_metadata = None
        self._last_raw_response_body_base64 = None

    def _get_model_metadata(self):
        """Read the provider's current CAMS Global run metadata once per client."""
        if self._model_metadata_loaded:
            return self._model_metadata

        self._model_metadata_loaded = True
        metadata_observed_at_utc = (
            datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        )
        try:
            response = self.session.get(
                settings.OPEN_METEO_AIR_QUALITY_MODEL_METADATA_URL,
                params={},
                timeout=settings.REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            payload = response.json()
            metadata_observed_at_utc = (
                datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            )
            required = (
                "last_run_initialisation_time",
                "last_run_availability_time",
                "temporal_resolution_seconds",
                "update_interval_seconds",
            )
            if not isinstance(payload, dict) or any(
                key not in payload for key in required
            ):
                raise ValueError("CAMS metadata response is missing required fields")

            def utc_epoch(field):
                value = payload[field]
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"CAMS metadata {field} must be a numeric epoch")
                return (
                    datetime.fromtimestamp(value, timezone.utc)
                    .isoformat()
                    .replace("+00:00", "Z")
                )

            native_interval = payload["temporal_resolution_seconds"]
            update_interval = payload["update_interval_seconds"]
            if (
                isinstance(native_interval, bool)
                or not isinstance(native_interval, int)
                or native_interval <= 0
                or isinstance(update_interval, bool)
                or not isinstance(update_interval, int)
                or update_interval <= 0
            ):
                raise ValueError(
                    "CAMS temporal/update intervals must be positive integers"
                )

            self._model_metadata = {
                "metadata_status": "available",
                "metadata_binding_status": "latest_model_metadata_not_bound_to_individual_response",
                "metadata_observed_at_utc": metadata_observed_at_utc,
                "provider_model_code": "cams_global",
                "provider_run_initialisation_utc": utc_epoch(
                    "last_run_initialisation_time"
                ),
                "provider_run_available_at_utc": utc_epoch(
                    "last_run_availability_time"
                ),
                "native_model_interval_seconds": native_interval,
                "provider_update_interval_seconds": update_interval,
                "provider_data_end_time_utc": (
                    utc_epoch("data_end_time")
                    if payload.get("data_end_time") is not None
                    else None
                ),
                "metadata_source_url": settings.OPEN_METEO_AIR_QUALITY_MODEL_METADATA_URL,
            }
        except (
            requests.exceptions.RequestException,
            ValueError,
            TypeError,
            OverflowError,
        ) as error:
            logger.warning("CAMS Global model metadata unavailable: %s", error)
            self._model_metadata = {
                "metadata_status": "unavailable",
                "metadata_binding_status": "latest_model_metadata_not_bound_to_individual_response",
                "metadata_observed_at_utc": metadata_observed_at_utc,
                "provider_model_code": "cams_global",
                "provider_run_initialisation_utc": None,
                "provider_run_available_at_utc": None,
                "native_model_interval_seconds": None,
                "provider_update_interval_seconds": None,
                "provider_data_end_time_utc": None,
                "metadata_source_url": settings.OPEN_METEO_AIR_QUALITY_MODEL_METADATA_URL,
            }
        return self._model_metadata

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

    def get_governorate_data(self, governorate):

        location = GOVERNORATES[governorate]
        params = {
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "hourly": ",".join(settings.OPEN_METEO_AIR_QUALITY_VARIABLES),
            # UTC is the canonical event-time contract; Cairo is reporting-only.
            "timezone": "UTC",
            # The AQI Gold product requires a full 24-hour historical window.
            # The Air Quality API defaults past_days to 0 (today only), which
            # leaves just ~12 completed hours available after the model's
            # latest common hour. Request yesterday as well as the forecast.
            "past_days": 1,
            "forecast_days": settings.OPEN_METEO_FORECAST_DAYS,
            # Egypt is outside CAMS Europe; explicitly select the global domain.
            "domains": settings.OPEN_METEO_AIR_QUALITY_DOMAIN,
        }

        data = validate_open_meteo_utc_response(self._get(params))
        retrieved_at_utc = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        return {
            "source": "open_meteo_air_quality",
            "governorate": governorate,
            "governorate_ar": location["name_ar"],
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "requested_domain": params.get("domains"),
            "requested_forecast_days": params.get("forecast_days"),
            "endpoint": self.base_url,
            "request_parameters": dict(params),
            "retrieved_at_utc": retrieved_at_utc,
            "response_metadata": dict(self._last_response_metadata or {}),
            "raw_response_body_base64": self._last_raw_response_body_base64,
            "provider_model_metadata": self._get_model_metadata(),
            "data": data,
        }

    def get_all_governorates(self):

        results = []
        failures = []

        for governorate in GOVERNORATES:
            try:
                result = self.get_governorate_data(governorate)
                results.append(result)

                logger.info("Air quality fetched for %s", governorate)

            except requests.exceptions.RequestException as error:
                logger.exception("Failed to fetch air quality for %s", governorate)
                failures.append(f"{governorate}: {error}")

        if failures:
            raise RuntimeError(
                "Open-Meteo Air Quality fetch failed for governorates: "
                + "; ".join(failures)
            )

        return results

    def close(self):
        self.session.close()
