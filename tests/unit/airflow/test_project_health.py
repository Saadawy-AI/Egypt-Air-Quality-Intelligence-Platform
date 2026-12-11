"""Unit tests for read-only cross-layer EAQI health checks."""

from datetime import datetime, timedelta
from pathlib import Path
import sys

from types import SimpleNamespace

import pytest

DAGS_DIR = Path(__file__).resolve().parents[3] / "05_Orchestration" / "Airflow" / "dags"
if str(DAGS_DIR) not in sys.path:
    sys.path.insert(0, str(DAGS_DIR))

import platform_health_checks as health  # noqa: E402
from platform_health_checks import (  # noqa: E402
    EXPECTED_DATABRICKS_JOBS,
    REQUIRED_EVENTHUB_TOPICS,
    check_databricks_jobs_readiness,
    check_eventhubs_topics,
    check_ml_release_status,
    validate_aqi_snapshot,
    validate_cams_eac4_snapshot,
    validate_monthly_snapshot,
)


def _aqi_snapshot(*, hours=48, now=None, retrieval_age_minutes=5, staggered=False):
    now = now or datetime.fromisoformat("2026-12-10T12:00:00+02:00")
    retrieved = now - timedelta(minutes=retrieval_age_minutes)
    latest_model_hour = datetime.fromisoformat("2026-12-10T10:00:00")
    codes = [f"{index:02d}" for index in range(1, 28)]
    series = []
    for index, code in enumerate(codes):
        for hour in range(1, hours + 1):
            timestamp = latest_model_hour + timedelta(hours=hour)
            if staggered and index == 26 and hour == hours:
                timestamp += timedelta(hours=1)
            series.append(
                {
                    "governorate_code": code,
                    "event_time_cairo": timestamp.isoformat(),
                    "is_forecast": True,
                    "is_complete": True,
                }
            )
    return {
        "validation_status": "passed",
        "reporting_timezone": "Africa/Cairo",
        "current": [{"governorate_code": code} for code in codes],
        "series": series,
        "latest_common_model_hour_cairo": latest_model_hour.isoformat(),
        "earliest_retrieval_cairo": retrieved.isoformat(),
        "source_freshness_threshold_minutes": 180,
    }


def test_aqi_snapshot_accepts_27_governorates_with_48_common_hours():
    result = validate_aqi_snapshot(
        _aqi_snapshot(), now=datetime.fromisoformat("2026-12-10T12:00:00+02:00")
    )
    assert result["status"] == "healthy"
    assert result["governorates"] == 27
    assert result["common_future_hours"] == 48
    assert result["minimum_governorate_future_hours"] == 48


def test_aqi_snapshot_rejects_gap_even_when_total_forecast_count_is_48():
    snapshot = _aqi_snapshot()
    latest_hour = datetime.fromisoformat("2026-12-10T10:00:00")
    missing_hour = (latest_hour + timedelta(hours=24)).isoformat()
    extra_hour = (latest_hour + timedelta(hours=49)).isoformat()
    snapshot["series"] = [
        row for row in snapshot["series"] if row["event_time_cairo"] != missing_hour
    ]
    snapshot["series"].extend(
        {
            "governorate_code": code,
            "event_time_cairo": extra_hour,
            "is_forecast": True,
            "is_complete": True,
        }
        for code in (row["governorate_code"] for row in snapshot["current"])
    )
    with pytest.raises(RuntimeError, match="missing common hourly instants"):
        validate_aqi_snapshot(
            snapshot, now=datetime.fromisoformat("2026-12-10T12:00:00+02:00")
        )


def test_aqi_snapshot_rejects_46_hour_horizon():
    with pytest.raises(RuntimeError, match="46/48"):
        validate_aqi_snapshot(
            _aqi_snapshot(hours=46),
            now=datetime.fromisoformat("2026-12-10T12:00:00+02:00"),
        )


def test_aqi_snapshot_requires_48_common_hours_not_only_48_per_governorate():
    with pytest.raises(RuntimeError, match="common future hourly instants"):
        validate_aqi_snapshot(
            _aqi_snapshot(staggered=True),
            now=datetime.fromisoformat("2026-12-10T12:00:00+02:00"),
        )


def test_aqi_snapshot_rejects_stale_source_retrieval():
    with pytest.raises(RuntimeError, match="stale or future-dated"):
        validate_aqi_snapshot(
            _aqi_snapshot(retrieval_age_minutes=181),
            now=datetime.fromisoformat("2026-12-10T12:00:00+02:00"),
        )


def test_aqi_snapshot_rejects_duplicate_or_missing_governorate():
    snapshot = _aqi_snapshot()
    snapshot["current"][-1]["governorate_code"] = snapshot["current"][0][
        "governorate_code"
    ]
    with pytest.raises(RuntimeError, match="27 unique governorates"):
        validate_aqi_snapshot(
            snapshot, now=datetime.fromisoformat("2026-12-10T12:00:00+02:00")
        )


def test_aqi_snapshot_normalizes_mixed_timezone_offsets():
    snapshot = _aqi_snapshot()
    snapshot["series"][0]["event_time_cairo"] = "2026-12-10T12:00:00+03:00"
    result = validate_aqi_snapshot(
        snapshot, now=datetime.fromisoformat("2026-12-10T12:00:00+02:00")
    )
    assert result["common_future_hours"] == 48


def test_monthly_snapshot_contract():
    snapshot = {
        "validation_status": "passed",
        "ranking": [{"governorate_code": str(i)} for i in range(27)],
        "counts": {"fact_rows": 324},
    }
    assert validate_monthly_snapshot(snapshot)["fact_rows"] == 324


def test_monthly_snapshot_rejects_wrong_fact_count():
    with pytest.raises(RuntimeError, match="324"):
        validate_monthly_snapshot(
            {
                "validation_status": "passed",
                "ranking": [{"governorate_code": str(i)} for i in range(27)],
                "counts": {"fact_rows": 323},
            }
        )


def test_cams_eac4_snapshot_contract():
    counts = {"hourly": 6696, "daily": 837, "monthly": 27}
    snapshot = {
        "validation_status": "passed",
        "independent_monthly_verification": "passed",
        "counts": counts,
        "hourly": [{}] * counts["hourly"],
        "daily": [{}] * counts["daily"],
        "monthly": [{}] * counts["monthly"],
    }
    assert validate_cams_eac4_snapshot(snapshot)["counts"] == counts


def test_cams_eac4_snapshot_rejects_missing_independent_verification():
    with pytest.raises(RuntimeError, match="independent monthly verification"):
        validate_cams_eac4_snapshot(
            {
                "validation_status": "passed",
                "independent_monthly_verification": "pending",
                "counts": {"hourly": 6696, "daily": 837, "monthly": 27},
                "hourly": [{}] * 6696,
                "daily": [{}] * 837,
                "monthly": [{}] * 27,
            }
        )


def test_streamlit_dashboard_health_endpoint(monkeypatch):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self, _limit):
            return b"ok"

    monkeypatch.setattr(health, "urlopen", lambda *_args, **_kwargs: Response())
    assert health.check_streamlit_dashboard() == {
        "status": "healthy",
        "http_status": 200,
    }


def test_eventhubs_health_reads_metadata_and_never_returns_credentials():
    captured = {}

    class FakeAdmin:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def list_topics(self):
            return REQUIRED_EVENTHUB_TOPICS | {"other-topic"}

        def close(self):
            captured["closed"] = True

    connection = SimpleNamespace(
        host="eaqi-prod.servicebus.windows.net",
        password="Endpoint=sb://eaqi-prod.servicebus.windows.net/;SharedAccessKeyName=ListenOnly;SharedAccessKey=secret-value",
    )
    result = check_eventhubs_topics(connection, FakeAdmin)
    assert result["status"] == "healthy"
    assert result["required_topics"] == sorted(REQUIRED_EVENTHUB_TOPICS)
    assert captured["bootstrap_servers"] == "eaqi-prod.servicebus.windows.net:9093"
    assert captured["security_protocol"] == "SASL_SSL"
    assert captured["sasl_plain_username"] == "$ConnectionString"
    assert captured["sasl_plain_password"] == connection.password
    assert captured["closed"] is True
    assert "api_version_auto_timeout_ms" not in captured
    assert "secret-value" not in repr(result)


def test_eventhubs_health_rejects_malformed_connection():
    connection = SimpleNamespace(host="bad host", password="not-a-connection-string")
    with pytest.raises(RuntimeError, match="connection is invalid"):
        check_eventhubs_topics(connection, object)


def test_databricks_readiness_uses_only_get_and_checks_all_seven_jobs():
    env = {key: str(100 + index) for index, key in enumerate(EXPECTED_DATABRICKS_JOBS)}
    calls = []

    def fake_request(method, path):
        calls.append((method, path))
        job_id = path.rsplit("=", 1)[1]
        key_index = int(job_id) - 100
        expected_name = list(EXPECTED_DATABRICKS_JOBS.values())[key_index]
        return {"job_id": int(job_id), "settings": {"name": expected_name}}

    result = check_databricks_jobs_readiness(env, fake_request)
    assert result["status"] == "healthy"
    assert result["jobs_checked"] == 7
    assert len(calls) == 7
    assert all(method == "GET" for method, _ in calls)
    assert all(path.startswith("/api/2.1/jobs/get?job_id=") for _, path in calls)


def test_databricks_readiness_fails_closed_on_job_definition_drift():
    env = {key: str(100 + index) for index, key in enumerate(EXPECTED_DATABRICKS_JOBS)}
    with pytest.raises(RuntimeError, match="definition drift"):
        check_databricks_jobs_readiness(
            env, lambda *_: {"settings": {"name": "wrong-job"}}
        )


def test_ml_policy_is_safely_disabled_by_default():
    assert check_ml_release_status({}) == {
        "status": "disabled_by_policy",
        "training_enabled": False,
    }


def test_ml_policy_never_treats_presence_as_approval():
    assert check_ml_release_status({"EAQI_ML_TRAINING_ENABLED": "false"}) == {
        "status": "disabled_by_policy",
        "training_enabled": False,
    }


def test_ml_enabled_health_check_fails_closed_without_deployed_gate():
    with pytest.raises(RuntimeError, match="Training gate is not deployed"):
        check_ml_release_status(
            {
                "EAQI_ML_TRAINING_ENABLED": "true",
                "DATABRICKS_ML_JOB_ID": "12345",
                "EAQI_TRAINING_GATE_PATH": "Z:/missing/training_gate.py",
                "EAQI_TRAINING_APPROVAL_PATH": "Z:/missing/approval.json",
            }
        )


def test_hourly_aqi_export_uses_the_shared_48_hour_gate():
    dag_source = (DAGS_DIR / "eaqi_databricks_data_pipeline.py").read_text(
        encoding="utf-8"
    )
    assert "from platform_health_checks import validate_aqi_snapshot" in dag_source
    assert "validate_aqi_snapshot(snapshot)" in dag_source
