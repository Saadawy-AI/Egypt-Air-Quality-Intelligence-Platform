import collections
import hashlib
import json
import os
from pathlib import Path
import pyarrow.parquet as pq

root = Path(__file__).resolve().parents[1]
panel_setting = Path(
    os.getenv("EAQI_MULTISOURCE_PANEL_OUTPUT", "data/processed/ml_multisource_v4")
)
panel_root = panel_setting if panel_setting.is_absolute() else root / panel_setting
out = panel_root / "canonical_adapter_staging"
p = out / "canonical_source_vintage_records.parquet"
manifest = json.loads(
    (out / "canonical_adapter_artifact_manifest.json").read_text(encoding="utf-8")
)
print(
    {
        "root": str(root),
        "panel_setting": str(panel_setting),
        "panel_root": str(panel_root),
        "p": str(p),
        "exists": p.exists(),
        "size": p.stat().st_size if p.exists() else None,
    }
)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


registry_hash_matches = sha256(panel_root / "panel_manifest.json") == manifest.get(
    "source_panel_registry_sha256"
)
verified = {}
for rel, meta in manifest["artifacts"].items():
    artifact = root / rel
    verified[rel] = (
        artifact.exists()
        and artifact.stat().st_size == meta["bytes"]
        and sha256(artifact) == meta["sha256"]
    )
f = pq.ParquetFile(p)
counts = collections.Counter()
for batch in f.iter_batches(batch_size=50000, columns=["adapter_status"]):
    counts.update(batch.column("adapter_status").to_pylist())
jsonl = out / "canonical_source_vintage_records.jsonl"
result = {
    "parquet_rows": f.metadata.num_rows,
    "row_groups": f.metadata.num_row_groups,
    "status_counts": dict(counts),
    "bytes": p.stat().st_size,
    "artifact_hashes_verified": verified,
    "all_artifact_hashes_verified": all(verified.values()),
    "source_panel_registry_hash_verified": registry_hash_matches,
    "oversized_jsonl_removed": not jsonl.exists(),
}
print(result)
if f.metadata.num_rows != 1026359 or counts != {
    "BLOCKED_MISSING_REQUIRED_SOURCE_EVIDENCE": 1026359
}:
    raise SystemExit("canonical staging verification failed")
if not all(verified.values()) or not registry_hash_matches or jsonl.exists():
    raise SystemExit(
        "artifact integrity, registry binding, or cleanup verification failed"
    )
