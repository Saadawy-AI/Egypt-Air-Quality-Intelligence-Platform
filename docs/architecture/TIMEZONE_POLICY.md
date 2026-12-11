# EAQI Project Timezone Contract

## Authoritative business timezone

The project's single reporting and operational timezone is the IANA zone:

- Name: Africa/Cairo
- Configuration: PROJECT_TIMEZONE=Africa/Cairo
- Python: zoneinfo.ZoneInfo("Africa/Cairo")
- Airflow: core.default_timezone = Africa/Cairo; DAG start dates are Cairo-aware.
- Databricks scheduled jobs: timezone_id = Africa/Cairo.
- Streamlit: every timestamp, retrieval time, model hour, forecast label, and publication time is rendered in Africa/Cairo.
- Application logs: timestamps are formatted in Africa/Cairo.
- Daily/monthly business boundaries: derive the reporting date after projecting the event instant into Africa/Cairo.

Do not hard-code UTC+2 or UTC+3. Africa/Cairo contains the applicable daylight-saving transitions and must be used through an IANA timezone database.

## Canonical event-time storage

UTC remains the canonical representation of an absolute event instant in Bronze/Silver/Delta and source lineage. This is an internal technical representation, not the project's reporting timezone.

Every consumer-facing timestamp and every business-calendar derivation must be projected to Africa/Cairo. Normalized source records carry:
- timestamp: canonical UTC instant;
- metadata.event_time_cairo: ISO-8601 Cairo projection;
- metadata.reporting_timezone: Africa/Cairo.

Open-Meteo is deliberately requested in UTC because its hourly timestamps then map unambiguously to absolute instants across Cairo's daylight-saving transitions. Do not replace this with naive local timestamps. Convert to Cairo at the reporting/business boundary.

## Spark and Delta

Keep Spark's canonical event-time parsing/session timezone at UTC where required for deterministic timestamp interpretation and streaming checkpoint compatibility. In Gold:
- preserve event_time_utc;
- derive event_time_cairo using the IANA Africa/Cairo zone;
- derive reporting_date/date_key from the Cairo projection, never directly from UTC;
- store reporting_timezone alongside the projected timestamp;
- never label a UTC timestamp as Cairo or append a fixed +02:00/+03:00 offset manually.

For historical daily aggregation, each Cairo calendar day has its own expected number of hourly instants (23, 24, or 25 when a DST transition applies). Daily completeness must be evaluated against that local-day expectation.

## User-facing rule

No dashboard, table label, log line, report, notification, Airflow schedule, or project documentation should present UTC as the user's local/business time. Technical UTC fields may remain available for lineage and debugging, but must be explicitly named *_utc and must not drive local date labels.

## Validation

Tests must cover:
- Cairo winter offset;
- Cairo summer offset;
- the start and end of daylight saving;
- conversion of event instants to local reporting dates;
- local-day expected-hour counts across DST changes.
