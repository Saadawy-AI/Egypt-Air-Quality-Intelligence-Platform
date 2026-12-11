"""Regression tests for the read-only OpenAQ Silver Parquet compatibility audit."""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "verify_dwh_source_schema_compatibility.py"


def _write_parquet(
    path: Path,
    *,
    ids: list[str | None],
    include_optional: bool = False,
    event_time_unit: str = "ns",
) -> None:
    schema = pa.schema(
        [
            pa.field("record_id", pa.string()),
            pa.field("timestamp", pa.string()),
            pa.field("event_time", pa.timestamp(event_time_unit)),
            pa.field("data", pa.string()),
            pa.field("metadata", pa.string()),
        ]
        + (
            [pa.field("ingestion_date", pa.string()), pa.field("batch_id", pa.string())]
            if include_optional
            else []
        )
    )
    columns: dict[str, list[object]] = {
        "record_id": ids,
        "timestamp": ["2026-12-01T00:00:00Z"] * len(ids),
        "event_time": [datetime(2026, 12, 1)] * len(ids),
        "data": ["{}"] * len(ids),
        "metadata": ["{}"] * len(ids),
    }
    if include_optional:
        columns["ingestion_date"] = ["2026-12-01"] * len(ids)
        columns["batch_id"] = ["batch-1"] * len(ids)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pydict(columns, schema=schema), path)


def _run(source: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--source-dir", str(source)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_missing_source_path_is_not_run(tmp_path: Path) -> None:
    result = _run(tmp_path / "does-not-exist")
    assert result.returncode == 2
    assert "SOURCE_SCHEMA_COMPATIBILITY=NOT_RUN_SOURCE_PATH_MISSING" in result.stdout


def test_empty_source_directory_is_not_run(tmp_path: Path) -> None:
    source = tmp_path / "silver"
    source.mkdir()
    result = _run(source)
    assert result.returncode == 2
    assert "SOURCE_SCHEMA_COMPATIBILITY=NOT_RUN_NO_ACTIVE_DATA" in result.stdout


def test_union_reads_schema_variants_and_optional_columns(tmp_path: Path) -> None:
    source = tmp_path / "silver"
    _write_parquet(
        source / "part-a.parquet",
        ids=["a"],
        include_optional=True,
        event_time_unit="us",
    )
    _write_parquet(
        source / "nested" / "part-b.parquet", ids=["b"], event_time_unit="ns"
    )
    result = _run(source)
    assert result.returncode == 0, result.stderr
    assert "PASS permissive schema union read 2 rows from 2 files" in result.stdout
    assert "SOURCE_SCHEMA_COMPATIBILITY=PASS" in result.stdout
    assert "ingestion_date=True, batch_id=True" in result.stdout


def test_duplicate_record_ids_fail_union_audit(tmp_path: Path) -> None:
    source = tmp_path / "silver"
    _write_parquet(source / "part-a.parquet", ids=["same"])
    _write_parquet(source / "part-b.parquet", ids=["same"])
    result = _run(source)
    assert result.returncode != 0
    assert "Duplicate record_id found after schema union" in result.stderr


def test_null_record_id_fails_union_audit(tmp_path: Path) -> None:
    source = tmp_path / "silver"
    _write_parquet(source / "part-a.parquet", ids=[None])
    result = _run(source)
    assert result.returncode != 0
    assert "Null record_id found after schema union" in result.stderr
