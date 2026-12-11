"""Five-day Egyptian governorate forecast product contract and fail-closed checks.

This module is source-agnostic: it validates forecast product rows, not model skill.
It never converts reanalysis or provider model output into station observations.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from math import isfinite
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")
DEFAULT_HORIZON_DAYS = 5
MAX_HORIZON_DAYS = 5
EXPECTED_GOVERNORATE_COUNT = 27
PERIODS = {
    "MORNING": (time(6, 0), time(12, 0), 0),
    "MIDDAY": (time(12, 0), time(18, 0), 0),
    "EVENING_NIGHT": (time(18, 0), time(6, 0), 1),
}
POLLUTANTS = ("PM25", "PM10")
PASS_QUALITY_STATUSES = {"PASS", "PASSED"}


@dataclass(frozen=True)
class ForecastPeriodSlot:
    """One local forecast period and its timezone-aware UTC boundaries."""

    forecast_date: str
    period_code: str
    interval_start_local: str
    interval_end_local: str
    interval_start_utc: str
    interval_end_utc: str


@dataclass(frozen=True)
class ForecastCoverageReport:
    """Coverage and integrity summary for one forecast batch."""

    expected_rows: int
    valid_unique_rows: int
    duplicate_key_count: int
    unexpected_row_count: int
    invalid_row_count: int
    complete_dates: tuple[str, ...]
    incomplete_dates: tuple[str, ...]
    missing_rows_by_date: dict[str, int]
    metadata_conflicts: dict[str, tuple[str, ...]]
    horizon_complete: bool

    def to_dict(self) -> dict:
        """Return a JSON-serializable report."""
        return asdict(self)


def _coerce_local_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("local_now must be timezone-aware; use Africa/Cairo.")
        return value.astimezone(CAIRO).date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("Date strings must use YYYY-MM-DD.") from exc
    raise TypeError("Expected a date, an aware datetime, or YYYY-MM-DD string.")


def forecast_selection_dates(
    local_now: date | datetime | str,
    *,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
) -> tuple[date, ...]:
    """Return the rolling selection window, starting tomorrow in Cairo."""
    if not 1 <= horizon_days <= MAX_HORIZON_DAYS:
        raise ValueError(f"horizon_days must be between 1 and {MAX_HORIZON_DAYS}.")
    today = _coerce_local_date(local_now)
    return tuple(
        today + timedelta(days=offset) for offset in range(1, horizon_days + 1)
    )


def _utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def build_forecast_period_slots(
    local_now: date | datetime | str,
    *,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
) -> tuple[ForecastPeriodSlot, ...]:
    """Build the 3 Cairo-local periods for each of the next 1..5 dates.

    EVENING_NIGHT is attributed to its starting local date and ends at 06:00
    on the next local date. ZoneInfo handles Cairo's applicable UTC offset.
    """
    slots: list[ForecastPeriodSlot] = []
    for forecast_date in forecast_selection_dates(local_now, horizon_days=horizon_days):
        for period_code, (start_clock, end_clock, end_day_offset) in PERIODS.items():
            end_date = forecast_date + timedelta(days=end_day_offset)
            start_local = datetime.combine(forecast_date, start_clock, tzinfo=CAIRO)
            end_local = datetime.combine(end_date, end_clock, tzinfo=CAIRO)
            if end_local <= start_local:
                raise ValueError(
                    f"Invalid local interval for {forecast_date} {period_code}."
                )
            slots.append(
                ForecastPeriodSlot(
                    forecast_date=forecast_date.isoformat(),
                    period_code=period_code,
                    interval_start_local=start_local.isoformat(),
                    interval_end_local=end_local.isoformat(),
                    interval_start_utc=_utc_iso(start_local),
                    interval_end_utc=_utc_iso(end_local),
                )
            )
    expected = horizon_days * len(PERIODS)
    if len(slots) != expected:
        raise AssertionError(f"Expected {expected} period slots, built {len(slots)}.")
    return tuple(slots)


def _normalize_governorate_code(value: object) -> str:
    code = str(value).strip()
    if not code:
        raise ValueError("missing_governorate_code")
    return code.zfill(2)


def _normalize_forecast_date(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    try:
        return date.fromisoformat(str(value).strip()).isoformat()
    except ValueError as exc:
        raise ValueError("invalid_forecast_date") from exc


def _parse_aware_datetime(value: object, field_name: str) -> datetime:
    try:
        parsed = (
            value
            if isinstance(value, datetime)
            else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid_{field_name}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"naive_{field_name}")
    return parsed.astimezone(timezone.utc)


def _row_key(row: Mapping[str, object]) -> tuple[str, str, str, str]:
    governorate = _normalize_governorate_code(row.get("governorate_code"))
    forecast_date = _normalize_forecast_date(row.get("forecast_date"))
    period = str(row.get("period_code", "")).strip().upper()
    pollutant = str(row.get("pollutant", "")).strip().upper().replace(".", "")
    if period not in PERIODS:
        raise ValueError("invalid_period_code")
    if pollutant not in POLLUTANTS:
        raise ValueError("invalid_pollutant")
    return governorate, forecast_date, period, pollutant


def _validate_prediction_row(row: Mapping[str, object]) -> list[str]:
    errors: list[str] = []
    try:
        prediction = float(row.get("prediction"))
        if not isfinite(prediction):
            errors.append("non_finite_prediction")
        elif prediction < 0:
            errors.append("negative_prediction")
    except (TypeError, ValueError):
        errors.append("invalid_prediction")

    quality = str(row.get("quality_status", "")).strip().upper()
    if quality not in PASS_QUALITY_STATUSES:
        errors.append("quality_gate_not_passed")

    for field in (
        "forecast_batch_id",
        "model_version",
        "data_snapshot_id",
        "target_semantics",
    ):
        if not str(row.get(field, "")).strip():
            errors.append(f"missing_{field}")

    try:
        origin = _parse_aware_datetime(
            row.get("forecast_origin_utc"), "forecast_origin_utc"
        )
        generated = _parse_aware_datetime(
            row.get("generated_at_utc"), "generated_at_utc"
        )
        if generated < origin:
            errors.append("generated_before_forecast_origin")
    except ValueError as exc:
        errors.append(str(exc))
    return errors


def assess_forecast_coverage(
    records: Iterable[Mapping[str, object]],
    governorate_codes: Sequence[str],
    forecast_dates: Sequence[date | str],
) -> ForecastCoverageReport:
    """Validate the expected governorate/date/period/pollutant forecast grid.

    A date is complete only when all 27 governorates have all 3 periods for
    both pollutants, with one valid row per key. Duplicate, invalid, or
    unexpected rows prevent a full-horizon PASS; missing values are never
    imputed or interpolated here.
    """
    normalized_governorates = tuple(
        _normalize_governorate_code(code) for code in governorate_codes
    )
    if len(normalized_governorates) != EXPECTED_GOVERNORATE_COUNT:
        raise ValueError(
            f"Exactly {EXPECTED_GOVERNORATE_COUNT} governorates are required; "
            f"received {len(normalized_governorates)}."
        )
    if len(set(normalized_governorates)) != len(normalized_governorates):
        raise ValueError("Governorate codes must be unique.")

    normalized_dates = tuple(_normalize_forecast_date(item) for item in forecast_dates)
    if not 1 <= len(normalized_dates) <= MAX_HORIZON_DAYS:
        raise ValueError(f"forecast_dates must contain 1..{MAX_HORIZON_DAYS} dates.")
    if len(set(normalized_dates)) != len(normalized_dates):
        raise ValueError("Forecast dates must be unique.")
    ordered_dates = tuple(sorted(normalized_dates))
    parsed_dates = [date.fromisoformat(item) for item in ordered_dates]
    if any(
        (right - left).days != 1 for left, right in zip(parsed_dates, parsed_dates[1:])
    ):
        raise ValueError("Forecast dates must form a contiguous daily window.")

    expected_keys = {
        (governorate, forecast_date, period, pollutant)
        for governorate in normalized_governorates
        for forecast_date in ordered_dates
        for period in PERIODS
        for pollutant in POLLUTANTS
    }
    valid_keys: set[tuple[str, str, str, str]] = set()
    seen_keys: set[tuple[str, str, str, str]] = set()
    duplicate_keys: set[tuple[str, str, str, str]] = set()
    unexpected_rows = 0
    invalid_rows = 0
    metadata_values: dict[str, set[str]] = {
        field: set()
        for field in (
            "forecast_batch_id",
            "forecast_origin_utc",
            "generated_at_utc",
            "model_version",
            "data_snapshot_id",
            "target_semantics",
        )
    }

    for row in records:
        if not isinstance(row, Mapping):
            invalid_rows += 1
            continue
        try:
            key = _row_key(row)
        except ValueError:
            invalid_rows += 1
            continue
        if key not in expected_keys:
            unexpected_rows += 1
            continue
        if key in seen_keys:
            duplicate_keys.add(key)
        seen_keys.add(key)

        row_errors = _validate_prediction_row(row)
        if row_errors:
            invalid_rows += 1
            continue
        valid_keys.add(key)
        for field in metadata_values:
            raw_value = str(row.get(field, "")).strip()
            if field.endswith("_utc"):
                try:
                    raw_value = _parse_aware_datetime(row.get(field), field).isoformat()
                except ValueError:
                    pass
            metadata_values[field].add(raw_value)

    # A duplicated business key is ambiguous even if one duplicate is valid.
    valid_keys.difference_update(duplicate_keys)
    metadata_conflicts = {
        field: tuple(sorted(values))
        for field, values in metadata_values.items()
        if len(values) > 1
    }

    rows_per_date = EXPECTED_GOVERNORATE_COUNT * len(PERIODS) * len(POLLUTANTS)
    complete_dates: list[str] = []
    incomplete_dates: list[str] = []
    missing_rows_by_date: dict[str, int] = {}
    for forecast_date in ordered_dates:
        expected_for_date = {key for key in expected_keys if key[1] == forecast_date}
        date_keys = {key for key in valid_keys if key[1] == forecast_date}
        missing_count = len(expected_for_date - date_keys)
        missing_rows_by_date[forecast_date] = missing_count
        if len(date_keys) == rows_per_date and not any(
            key[1] == forecast_date for key in duplicate_keys
        ):
            complete_dates.append(forecast_date)
        else:
            incomplete_dates.append(forecast_date)

    horizon_complete = (
        len(complete_dates) == len(ordered_dates)
        and not duplicate_keys
        and unexpected_rows == 0
        and invalid_rows == 0
        and not metadata_conflicts
    )
    return ForecastCoverageReport(
        expected_rows=len(expected_keys),
        valid_unique_rows=len(valid_keys),
        duplicate_key_count=len(duplicate_keys),
        unexpected_row_count=unexpected_rows,
        invalid_row_count=invalid_rows,
        complete_dates=tuple(complete_dates),
        incomplete_dates=tuple(incomplete_dates),
        missing_rows_by_date=missing_rows_by_date,
        metadata_conflicts=metadata_conflicts,
        horizon_complete=horizon_complete,
    )
