"""Regression contracts for the EAQI operational analytics remediation."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_cams_global_native_and_api_temporal_resolution_are_distinct():
    silver = read("scripts/cams_raw_to_silver_pyspark.py")
    gold = read(
        "04_Big_Data_Processing/Gold/Monthly/publish_governorate_monthly_gold.py"
    )
    silver_compact = "".join(silver.split())
    gold_compact = "".join(gold.split())

    assert '"provider_native_temporal_resolution_seconds":10800' in silver_compact
    assert '"api_requested_temporal_resolution_seconds":3600' in silver_compact
    assert 'F.array_distinct("item.hourly.time")' in silver_compact
    assert 'F.array_min("item.hourly.time")' in silver_compact
    assert 'F.array_max("item.hourly.time")' in silver_compact
    assert '"native_temporal_resolution_seconds":10800' in gold_compact
    assert '"api_requested_temporal_resolution_seconds":3600' in gold_compact


def test_aqi_gold_preserves_source_lineage_and_rejects_same_retrieval_conflicts():
    source = read("04_Big_Data_Processing/Gold/AQI/publish_governorate_aqi_gold.py")
    tree = ast.parse(source)

    for field in (
        "source_batch_ref",
        "extraction_run_ref",
        "source_envelope_version",
        "response_content_sha256",
        "content_fingerprint",
    ):
        assert f'"{field}"' in source

    assert "lineage_valid_expr" in source
    assert (
        "^p2-[0-9a-f]{64}$" in source
    )  # Silver fingerprints carry the p2 version prefix.
    assert "lineage_legacy_rows_excluded" in source
    assert "retrieval_conflicts" in source
    dedupe_assignment = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "dedupe_window"
            for target in node.targets
        )
    )
    dedupe_source = ast.get_source_segment(source, dedupe_assignment)
    assert "retrieved_at_utc" in dedupe_source
    assert "record_id" in dedupe_source
    assert "provider_run_initialisation_utc" not in dedupe_source


def test_snapshot_dags_retrieve_validate_and_atomically_publish_outputs():
    aqi = read("05_Orchestration/Airflow/dags/eaqi_databricks_data_pipeline.py")
    monthly = read("05_Orchestration/Airflow/dags/eaqi_monthly_pm25_analytics.py")

    for source in (aqi, monthly):
        assert "/api/2.1/jobs/runs/get-output" in source
        assert 'notebook_output.get("truncated")' in source
        assert "temporary.replace(target)" in source
        assert "json.loads(raw)" in source

    assert "source_retrieval_age_minutes_at_export" in aqi
    assert "governorates" in monthly
    assert "fact_rows" in monthly


def test_operations_telemetry_is_real_and_bounded():
    collector = read("10_Notifications/notifications/platform_collector.py")
    worker = read("10_Notifications/notifications/worker.py")

    assert "/containers/{container_id}/stats?stream=false" in collector
    assert "RestartCount" in collector
    assert "SERVICE_STATUS_RETENTION_DAYS" in collector
    assert "DELETE FROM service_status_events" in collector
    assert "power(2, GREATEST(d.attempt_count - 1, 0))" in worker
    assert "ON CONFLICT (channel, recipient_ref) DO NOTHING" in worker
    assert "html.escape(str(message))" in worker


def test_silver_retains_new_retrieval_occurrences_when_payload_is_unchanged():
    silver = read("04_Big_Data_Processing/Silver/silver/ingestion.py")
    assert (
        "source_batch_ref"
        in silver[
            silver.index("def prepare_payload_aware_dedupe") : silver.index(
                "def restore_logical_record_id"
            )
        ]
    )
    assert "dropDuplicatesWithinWatermark" in silver


def test_silver_foreach_batch_captures_cloud_paths_for_connect_workers():
    silver = read("04_Big_Data_Processing/Silver/silver/ingestion.py")
    assert "silver_base_path = SILVER_BASE_PATH" in silver
    assert "quarantine_base_path = QUARANTINE_BASE_PATH" in silver
    assert "publish_notifications = SILVER_PUBLISH_NOTIFICATIONS" in silver
    assert "publish_notifications" in silver
    assert "silver_base_path," in silver
    assert "quarantine_base_path," in silver
    assert "def write_batch(" in silver
    write_batch = silver[
        silver.index("def write_batch(") : silver.index("def create_stream(")
    ]
    assert "exists(" not in write_batch
    assert "spark.read.parquet(silver_batch_path).count()" in write_batch
