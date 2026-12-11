"""Safely reconcile the isolated v7 OpenAQ refresh and restore immutable v6 bytes.

The v7 build helper is invoked through runpy; its function globals must be
updated directly. This recovery script validates the exact two known hashes
before swapping the old and new OpenAQ panel files.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pyarrow.parquet as pq

import sys

ROOT = Path(__file__).resolve().parents[1]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
V6 = ROOT / "data/processed/ml_multisource_v6"
V7 = ROOT / "data/processed/ml_multisource_v7"
BACKUP = Path(r"D:\Projects\EAQI_LOCAL_BACKUP_20261210")
PANEL = "openaq_measurements_bronze"
OLD_SHA = "dabc6768e232d96b46945532da53fc819fbaad0bea36d8c1a155dabcce057b31"
NEW_SHA = "d477fd582c40ad37c68bb2cd236141f37c88418856e385e2afae7286bdce313a"
OLD_ROWS = 1015
NEW_ROWS = 1022


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_meta(folder: Path) -> tuple[dict, Path]:
    manifest = json.loads((folder / "panel_manifest.json").read_text(encoding="utf-8"))
    metadata = manifest["panels"][PANEL]
    path = ROOT / metadata["file"]
    return manifest, path


def main() -> None:
    v6_manifest, v6_file = read_meta(V6)
    v7_manifest, v7_file = read_meta(V7)

    # Refuse all unexpected states: this makes the repair idempotent and bounded.
    v6_actual_sha = sha256(v6_file)
    v7_actual_sha = sha256(v7_file)
    if not (
        v6_manifest["panels"][PANEL]["sha256"] == OLD_SHA
        and v6_manifest["panels"][PANEL]["rows"] == OLD_ROWS
        and v6_actual_sha == NEW_SHA
        and pq.ParquetFile(v6_file).metadata.num_rows == NEW_ROWS
        and v7_manifest["panels"][PANEL]["sha256"] == OLD_SHA
        and v7_manifest["panels"][PANEL]["rows"] == NEW_ROWS
        and v7_actual_sha == OLD_SHA
        and pq.ParquetFile(v7_file).metadata.num_rows == OLD_ROWS
    ):
        raise RuntimeError(
            "Unexpected v6/v7 OpenAQ file/manifest state; refusing to swap."
        )

    BACKUP.mkdir(parents=True, exist_ok=True)
    new_backup = (
        BACKUP / "openaq_measurements_bronze_v6_rebuilt_1022_rows_pre_reconcile.parquet"
    )
    old_backup = (
        BACKUP
        / "openaq_measurements_bronze_v7_original_1015_rows_pre_reconcile.parquet"
    )
    if new_backup.exists() or old_backup.exists():
        raise RuntimeError("Recovery backup already exists; refusing to overwrite it.")
    shutil.copy2(v6_file, new_backup)
    shutil.copy2(v7_file, old_backup)

    # v7 receives the newly built 1,022-row panel; v6 regains its original 1,015-row bytes.
    shutil.copy2(new_backup, v7_file)
    shutil.copy2(old_backup, v6_file)

    v7_item = v7_manifest["panels"][PANEL]
    v7_item["file"] = v7_file.relative_to(ROOT).as_posix()
    v7_item["rows"] = NEW_ROWS
    v7_item["sha256"] = sha256(v7_file)
    v7_item["bytes"] = v7_file.stat().st_size
    v7_manifest["live_openaq_ingestion"] = {
        "run_ref": "openaq_live_20261210T140401Z_0c86160c",
        "topic": "openaq-measurements",
        "kafka_acknowledged_records": 7,
        "bronze_parquet_rows": 7,
        "bronze_parquet_sha256": "5abd44786b3abe42aaeffc402abadd7ea7d0dd98233e0b8642ebf649533a6175",
        "panel_rows_after_refresh": NEW_ROWS,
        "provider_availability_verified_records": 0,
    }
    (V7 / "panel_manifest.json").write_text(
        json.dumps(v7_manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if (
        sha256(v6_file) != OLD_SHA
        or pq.ParquetFile(v6_file).metadata.num_rows != OLD_ROWS
        or sha256(v7_file) != NEW_SHA
        or pq.ParquetFile(v7_file).metadata.num_rows != NEW_ROWS
        or sha256(v7_file) != v7_item["sha256"]
    ):
        raise RuntimeError(
            "Post-reconciliation checksum/row-count verification failed."
        )

    print(
        json.dumps(
            {
                "status": "V6_RESTORED_V7_RECONCILED",
                "v6": {
                    "rows": OLD_ROWS,
                    "sha256": sha256(v6_file),
                    "path": str(v6_file),
                },
                "v7": {
                    "rows": NEW_ROWS,
                    "sha256": sha256(v7_file),
                    "path": str(v7_file),
                },
                "backups": [str(new_backup), str(old_backup)],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
