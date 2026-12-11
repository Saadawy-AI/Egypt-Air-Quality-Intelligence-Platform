"""NOAA GFS forecast-vintage schedule for seven local Cairo-time target dates.

Targets remain CAMS EAC4 modeled-reanalysis period means. The 00Z cycle is
preferred for this historical cohort after archive checks found gaps in some
18Z/12Z cycle lead files. The schedule supports controlled alternate cycles,
but never infers provider publication or availability time.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")
UTC = timezone.utc
PERIODS = {
    "morning": (time(6), time(12), 0),
    "midday": (time(12), time(18), 0),
    "evening_night": (time(18), time(6), 1),
}
NATIVE_CADENCE_HOURS = 3
PREFERRED_FORECAST_CYCLE_UTC = 0
MAX_FORECAST_LEAD_HOURS = 186


@dataclass(frozen=True)
class ForecastSlot:
    target_date: str
    period: str
    interval_start_utc: str
    interval_end_utc: str
    forecast_origin_utc: str
    forecast_valid_time_utc: str
    forecast_lead_hours: int
    forecast_run_date: str


def _ceil_to_native_cadence(value: datetime) -> datetime:
    """Return the first 3-hourly UTC timestamp at or after value."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware")
    utc_value = value.astimezone(UTC)
    epoch_seconds = int(utc_value.timestamp())
    cadence = NATIVE_CADENCE_HOURS * 3600
    aligned = ((epoch_seconds + cadence - 1) // cadence) * cadence
    return datetime.fromtimestamp(aligned, tz=UTC)


def build_forecast_week(
    target_start_date: date | str,
    *,
    issue_hour_utc: int = PREFERRED_FORECAST_CYCLE_UTC,
) -> list[ForecastSlot]:
    """Build 21 period anchors for seven local target dates.

    The forecast issue is on the prior UTC date. For each local EAC4 period,
    the predictor anchor is the first native 3-hourly GFS valid time at or
    after the period start. With the 00Z issue, the final period anchor can
    reach 186 forecast hours, within the GFS 3-hourly output range.
    """
    if isinstance(target_start_date, str):
        target_start_date = date.fromisoformat(target_start_date)
    if issue_hour_utc not in {0, 6, 12, 18}:
        raise ValueError("GFS initialization hour must be 00, 06, 12, or 18 UTC")
    run_date = target_start_date - timedelta(days=1)
    issue_clock = time(issue_hour_utc)
    origin = datetime.combine(run_date, issue_clock, tzinfo=UTC)
    slots: list[ForecastSlot] = []

    for day_offset in range(7):
        local_date = target_start_date + timedelta(days=day_offset)
        for period, (start_clock, end_clock, end_offset) in PERIODS.items():
            start_local = datetime.combine(local_date, start_clock, tzinfo=CAIRO)
            end_date = local_date + timedelta(days=end_offset)
            end_local = datetime.combine(end_date, end_clock, tzinfo=CAIRO)
            interval_start = start_local.astimezone(UTC)
            interval_end = end_local.astimezone(UTC)
            valid_time = _ceil_to_native_cadence(interval_start)
            if valid_time >= interval_end:
                raise ValueError(f"No native 3-hour sample in {local_date} {period}")
            delta_seconds = (valid_time - origin).total_seconds()
            if delta_seconds <= 0 or delta_seconds % 3600:
                raise ValueError("Forecast valid time must be after initialization")
            lead_hours = int(delta_seconds // 3600)
            if lead_hours % NATIVE_CADENCE_HOURS:
                raise ValueError("GFS lead must align to the 3-hour forecast grid")
            if lead_hours > MAX_FORECAST_LEAD_HOURS:
                raise ValueError(
                    f"Seven-local-day target contract exceeded: lead={lead_hours}h"
                )
            slots.append(
                ForecastSlot(
                    target_date=local_date.isoformat(),
                    period=period,
                    interval_start_utc=interval_start.isoformat().replace(
                        "+00:00", "Z"
                    ),
                    interval_end_utc=interval_end.isoformat().replace("+00:00", "Z"),
                    forecast_origin_utc=origin.isoformat().replace("+00:00", "Z"),
                    forecast_valid_time_utc=valid_time.isoformat().replace(
                        "+00:00", "Z"
                    ),
                    forecast_lead_hours=lead_hours,
                    forecast_run_date=run_date.isoformat(),
                )
            )

    if len(slots) != 21:
        raise AssertionError(f"Expected 21 slots, built {len(slots)}")
    if len({slot.forecast_lead_hours for slot in slots}) != 21:
        raise AssertionError("Forecast lead times must be unique within a weekly run")
    return slots


def weekly_target_starts(
    start_date: date | str,
    end_date: date | str,
    *,
    stride_days: int = 7,
) -> list[date]:
    """Return non-overlapping seven-day target windows within the date range."""
    if isinstance(start_date, str):
        start_date = date.fromisoformat(start_date)
    if isinstance(end_date, str):
        end_date = date.fromisoformat(end_date)
    if stride_days < 7:
        raise ValueError("stride_days must be >= 7 to avoid overlapping target windows")
    result = []
    current = start_date
    while current + timedelta(days=6) <= end_date:
        result.append(current)
        current += timedelta(days=stride_days)
    return result


def slot_as_dict(slot: ForecastSlot) -> dict:
    return asdict(slot)
