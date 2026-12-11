from datetime import datetime, timedelta, timezone

from monitoring.oltp_repository import classify_service_sample, mask_recipient_ref


def test_healthy_service_requires_a_fresh_healthy_sample():
    now = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc)
    assert (
        classify_service_sample(
            "running", "healthy", now - timedelta(minutes=1), now=now
        )
        == "healthy"
    )


def test_running_without_healthcheck_is_not_misclassified_as_unhealthy():
    now = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc)
    assert (
        classify_service_sample("running", "unknown", now, now=now)
        == "running · no healthcheck"
    )


def test_stale_sample_is_reported_before_old_container_state():
    now = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc)
    assert (
        classify_service_sample(
            "running", "healthy", now - timedelta(minutes=8), now=now
        )
        == "stale"
    )


def test_missing_container_is_unhealthy_when_sample_is_fresh():
    now = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc)
    assert classify_service_sample("missing", "unhealthy", now, now=now) == "unhealthy"


def test_no_sample_is_never_sampled():
    assert classify_service_sample("running", "healthy", None) == "never sampled"


def test_recipient_reference_is_masked():
    assert mask_recipient_ref("1234567890") == "••••7890"
    assert mask_recipient_ref("1234") == "••••"
    assert mask_recipient_ref(None) == "—"
