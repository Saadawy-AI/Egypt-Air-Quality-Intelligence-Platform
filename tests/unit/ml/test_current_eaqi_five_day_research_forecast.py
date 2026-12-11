from datetime import date, datetime, timezone

import pytest

from scripts.run_current_eaqi_five_day_research_forecast import (
    build_five_day_slots,
    build_filter_params,
    available_cycle_candidates,
    validate_grib_body,
)


def test_current_18z_run_builds_five_days_and_fifteen_period_anchors():
    origin = datetime(2026, 12, 10, 18, tzinfo=timezone.utc)
    slots = build_five_day_slots(date(2026, 12, 11), origin)

    assert len(slots) == 15
    assert len({slot["forecast_lead_hours"] for slot in slots}) == 15
    assert min(slot["forecast_lead_hours"] for slot in slots) == 12
    assert max(slot["forecast_lead_hours"] for slot in slots) == 120
    assert {slot["target_date"] for slot in slots} == {
        "2026-12-11",
        "2026-12-12",
        "2026-12-13",
        "2026-12-14",
        "2026-12-15",
    }
    assert [slot["forecast_valid_time_utc"] for slot in slots[:3]] == [
        "2026-12-11T06:00:00Z",
        "2026-12-11T12:00:00Z",
        "2026-12-11T18:00:00Z",
    ]


def test_filter_request_uses_gfs_025_cycle_and_lead():
    origin = datetime(2026, 12, 10, 18, tzinfo=timezone.utc)
    params = build_filter_params(
        origin,
        lead_hours=12,
    )

    assert params["file"] == "gfs.t18z.pgrb2.0p25.f012"
    assert params["dir"] == "/gfs.20261210/18/atmos"
    assert params["var_TMP"] == "on"
    assert params["var_UGRD"] == "on"
    assert params["var_VGRD"] == "on"


def test_grib_body_validation_accepts_grib2_and_rejects_html():
    grib2 = b"GRIB" + b"\x00\x00\x00" + b"\x02" + b"\x00" * 1200 + b"7777"
    validate_grib_body(grib2, "test.grib2")

    with pytest.raises(ValueError, match="did not return a GRIB2"):
        validate_grib_body(b"<html>" + b"x" * 1200, "bad.grib2")


def test_five_day_slot_builder_rejects_leads_outside_training_feature_range():
    origin = datetime(2026, 12, 8, 18, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="exceeds the trained model"):
        build_five_day_slots(date(2026, 12, 11), origin)


def test_cycle_candidates_prefer_training_supported_hours():
    now = datetime(2026, 12, 10, 21, tzinfo=timezone.utc)
    candidates = available_cycle_candidates(now)

    assert [candidate.hour for candidate in candidates] == [18, 0, 12, 6]
    assert all(candidate.date() == now.date() for candidate in candidates)
