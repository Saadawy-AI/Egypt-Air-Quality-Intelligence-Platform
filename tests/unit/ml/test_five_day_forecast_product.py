from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from ml.inference.forecast_product import (
    PERIODS,
    assess_forecast_coverage,
    build_forecast_period_slots,
    forecast_selection_dates,
)

GOVERNORATES = tuple(
    f"{code:02d}"
    for code in (
        1,
        2,
        3,
        4,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        21,
        22,
        23,
        24,
        25,
        26,
        27,
        28,
        29,
        31,
        32,
        33,
        34,
        35,
    )
)


def _records(dates: tuple[date, ...]) -> list[dict]:
    rows = []
    for governorate in GOVERNORATES:
        for forecast_date in dates:
            for period in PERIODS:
                for pollutant in ("PM25", "PM10"):
                    rows.append(
                        {
                            "governorate_code": governorate,
                            "forecast_date": forecast_date.isoformat(),
                            "period_code": period,
                            "pollutant": pollutant,
                            "prediction": 42.5,
                            "quality_status": "PASS",
                            "forecast_batch_id": "batch-2026-12-10T00:00Z",
                            "forecast_origin_utc": "2026-12-10T00:00:00Z",
                            "generated_at_utc": "2026-12-10T04:00:00Z",
                            "model_version": "eaqi-candidate-v1",
                            "data_snapshot_id": "snapshot-001",
                            "target_semantics": "provider_forecast_output",
                        }
                    )
    return rows


def test_selection_dates_roll_forward_from_cairo_today():
    first = forecast_selection_dates("2026-12-10")
    next_day = forecast_selection_dates("2026-12-11")

    assert [item.isoformat() for item in first] == [
        "2026-12-11",
        "2026-12-12",
        "2026-12-13",
        "2026-12-14",
        "2026-12-15",
    ]
    assert [item.isoformat() for item in next_day] == [
        "2026-12-12",
        "2026-12-13",
        "2026-12-14",
        "2026-12-15",
        "2026-12-16",
    ]


def test_aware_datetime_is_converted_to_cairo_before_selecting_tomorrow():
    now_utc = datetime(2026, 12, 10, 22, 30, tzinfo=timezone.utc)
    dates = forecast_selection_dates(now_utc)
    # 22:30 UTC is 00:30 on 11 December in Cairo; tomorrow is 12 December.
    assert dates[0] == date(2026, 12, 12)


def test_naive_datetime_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        forecast_selection_dates(datetime(2026, 12, 10, 21, 0))


def test_five_day_calendar_has_15_slots_and_evening_night_ends_next_date():
    slots = build_forecast_period_slots("2026-12-10")
    assert len(slots) == 15
    final_evening = next(
        slot
        for slot in slots
        if slot.forecast_date == "2026-12-15" and slot.period_code == "EVENING_NIGHT"
    )
    assert final_evening.interval_start_local.startswith("2026-12-15T18:00")
    assert final_evening.interval_end_local.startswith("2026-12-16T06:00")
    assert final_evening.interval_end_utc == "2026-12-16T04:00:00Z"


def test_horizon_cannot_exceed_five_days():
    with pytest.raises(ValueError, match="between 1 and 5"):
        forecast_selection_dates("2026-12-10", horizon_days=7)


def test_complete_batch_is_810_rows_and_all_dates_are_selectable():
    dates = forecast_selection_dates("2026-12-10")
    report = assess_forecast_coverage(_records(dates), GOVERNORATES, dates)

    assert report.expected_rows == 810
    assert report.valid_unique_rows == 810
    assert report.complete_dates == tuple(item.isoformat() for item in dates)
    assert report.incomplete_dates == ()
    assert report.horizon_complete is True


def test_missing_slot_makes_only_its_date_unselectable():
    dates = forecast_selection_dates("2026-12-10")
    rows = _records(dates)
    rows.remove(
        next(
            row
            for row in rows
            if row["governorate_code"] == "12"
            and row["forecast_date"] == "2026-12-13"
            and row["period_code"] == "MIDDAY"
            and row["pollutant"] == "PM10"
        )
    )
    report = assess_forecast_coverage(rows, GOVERNORATES, dates)

    assert report.complete_dates == (
        "2026-12-11",
        "2026-12-12",
        "2026-12-14",
        "2026-12-15",
    )
    assert report.incomplete_dates == ("2026-12-13",)
    assert report.missing_rows_by_date["2026-12-13"] == 1
    assert report.horizon_complete is False


def test_duplicate_business_key_invalidates_its_date_and_batch():
    dates = forecast_selection_dates("2026-12-10")
    rows = _records(dates)
    rows.append(dict(rows[0]))
    report = assess_forecast_coverage(rows, GOVERNORATES, dates)

    assert report.duplicate_key_count == 1
    assert "2026-12-11" in report.incomplete_dates
    assert report.horizon_complete is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("prediction", -1),
        ("prediction", float("nan")),
        ("quality_status", "WARN"),
        ("forecast_origin_utc", "2026-12-10T00:00:00"),
        ("generated_at_utc", "2026-12-10T00:00:00"),
        ("model_version", ""),
    ],
)
def test_invalid_rows_do_not_count_toward_coverage(field, value):
    dates = forecast_selection_dates("2026-12-10")
    rows = _records(dates)
    rows[0][field] = value
    report = assess_forecast_coverage(rows, GOVERNORATES, dates)

    assert report.invalid_row_count == 1
    assert report.horizon_complete is False


def test_mixed_target_semantics_prevents_batch_acceptance():
    dates = forecast_selection_dates("2026-12-10")
    rows = _records(dates)
    rows[-1]["target_semantics"] = "modeled_reanalysis_emulation"
    report = assess_forecast_coverage(rows, GOVERNORATES, dates)

    assert "target_semantics" in report.metadata_conflicts
    assert report.horizon_complete is False


def test_unexpected_governorate_date_period_or_pollutant_is_rejected():
    dates = forecast_selection_dates("2026-12-10")
    rows = _records(dates)
    rows[0]["governorate_code"] = "99"
    report = assess_forecast_coverage(rows, GOVERNORATES, dates)

    assert report.unexpected_row_count == 1
    assert report.horizon_complete is False


def test_requires_27_unique_governorate_codes():
    dates = forecast_selection_dates("2026-12-10")
    with pytest.raises(ValueError, match="Exactly 27"):
        assess_forecast_coverage([], GOVERNORATES[:-1], dates)
    with pytest.raises(ValueError, match="unique"):
        assess_forecast_coverage([], (*GOVERNORATES[:-1], GOVERNORATES[0]), dates)
