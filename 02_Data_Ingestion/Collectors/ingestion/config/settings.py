import os
from pathlib import Path
from dotenv import load_dotenv

from ingestion.config.governorates import GOVERNORATES
from ingestion.config.kafka_security import default_bootstrap_servers


# ==========================================
# PROJECT PATHS
# ==========================================

PROJECT_ROOT = next(
    (
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "01_Data_Sources" / "Registry").is_dir()
    ),
    Path(__file__).resolve().parents[2],
)

load_dotenv(PROJECT_ROOT / ".env")


# ==========================================
# APPLICATION SETTINGS
# ==========================================


class Settings:
    PROJECT_NAME = "Egypt Air Quality Intelligence Platform"

    BASE_DIR = PROJECT_ROOT
    DATA_DIR = PROJECT_ROOT / "data"

    COUNTRY_CODE = "EG"
    TIMEZONE = os.getenv("PROJECT_TIMEZONE", "Africa/Cairo")
    GOVERNORATES = GOVERNORATES

    OPENAQ_API_KEY = os.getenv("OPENAQ_API_KEY")
    OPENAQ_BASE_URL = os.getenv("OPENAQ_BASE_URL", "https://api.openaq.org/v3")
    OPENAQ_PAGE_LIMIT = 1000

    OPEN_METEO_BASE_URL = os.getenv(
        "OPEN_METEO_BASE_URL", "https://air-quality-api.open-meteo.com/v1/air-quality"
    )
    OPEN_METEO_WEATHER_URL = os.getenv(
        "OPEN_METEO_WEATHER_URL", "https://api.open-meteo.com/v1/forecast"
    )
    OPEN_METEO_AIR_QUALITY_DOMAIN = os.getenv(
        "OPEN_METEO_AIR_QUALITY_DOMAIN", "cams_global"
    )
    OPEN_METEO_AIR_QUALITY_MODEL_METADATA_URL = os.getenv(
        "OPEN_METEO_AIR_QUALITY_MODEL_METADATA_URL",
        "https://openmeteo.s3.amazonaws.com/data/cams_global/static/meta.json",
    )

    # Request the configured horizon from both APIs. This setting does not
    # guarantee that every source/variable has non-null values for all days:
    # validate the returned timestamps and per-variable completeness.
    # Air Quality API accepts up to 7 days; Weather supports longer horizons.
    OPEN_METEO_FORECAST_DAYS = int(os.getenv("OPEN_METEO_FORECAST_DAYS", "7"))
    if not 1 <= OPEN_METEO_FORECAST_DAYS <= 7:
        raise ValueError("OPEN_METEO_FORECAST_DAYS must be between 1 and 7")

    OPEN_METEO_AIR_QUALITY_VARIABLES = [
        "pm10",
        "pm2_5",
        "carbon_monoxide",
        "nitrogen_dioxide",
        "sulphur_dioxide",
        "ozone",
        "dust",
        "uv_index",
        "us_aqi",
        "us_aqi_pm2_5",
        "us_aqi_pm10",
        "us_aqi_nitrogen_dioxide",
        "us_aqi_carbon_monoxide",
        "us_aqi_ozone",
        "us_aqi_sulphur_dioxide",
    ]
    OPEN_METEO_WEATHER_VARIABLES = [
        "temperature_2m",
        "relative_humidity_2m",
        "wind_speed_10m",
        "wind_direction_10m",
        "surface_pressure",
        "precipitation",
    ]

    KAFKA_BOOTSTRAP_SERVERS = default_bootstrap_servers()
    KAFKA_AIR_QUALITY_TOPIC = os.getenv("KAFKA_AIR_QUALITY_TOPIC", "air-quality")
    KAFKA_WEATHER_TOPIC = os.getenv("KAFKA_WEATHER_TOPIC", "weather")
    KAFKA_OPENAQ_TOPIC = os.getenv("KAFKA_OPENAQ_TOPIC", "openaq-measurements")

    REQUEST_TIMEOUT = int(os.getenv("INGESTION_REQUEST_TIMEOUT", "30"))
    MAX_RETRIES = int(os.getenv("INGESTION_MAX_RETRIES", "3"))
    RETRY_BACKOFF = float(os.getenv("INGESTION_RETRY_BACKOFF", "2"))
    LOG_LEVEL = os.getenv("INGESTION_LOG_LEVEL", "INFO")


settings = Settings()
