from pathlib import Path
import hashlib
import json
import pyarrow.parquet as pq

p = Path(
    "data/processed/ml_multisource_v6/canonical_adapter_staging/canonical_source_vintage_records.parquet"
)
m = json.loads(
    Path(
        "data/processed/ml_multisource_v6/canonical_adapter_staging/canonical_adapter_artifact_manifest.json"
    ).read_text()
)
x = p.read_bytes()[:8]
print(
    {
        "exists": p.exists(),
        "size": p.stat().st_size,
        "first": x,
        "last": p.read_bytes()[-8:],
        "sha": hashlib.sha256(p.read_bytes()).hexdigest(),
        "manifest": m["artifacts"][str(p).replace("/", "\\")]["sha256"]
        if str(p).replace("/", "\\") in m["artifacts"]
        else m["artifacts"].keys(),
    }
)
print(pq.ParquetFile(p).metadata.num_rows)
