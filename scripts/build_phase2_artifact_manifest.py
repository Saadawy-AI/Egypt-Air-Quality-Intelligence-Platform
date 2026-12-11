import hashlib
import json
from pathlib import Path

root = Path(r"data/processed/ml_multisource_v4/phase2_source_gates")
files = [
    "openaq_sensor_qa_profiles.csv",
    "cams_global_forecast_two_cohort_reference_panel.parquet",
    "phase2_source_gate_summary.json",
]
manifest = {
    "schema_version": "1.0",
    "status": "RESEARCH_PREPARATION_ONLY_NOT_TRAINING_APPROVAL",
    "artifacts": {},
}
for name in files:
    p = root / name
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    meta = {"sha256": h, "bytes": p.stat().st_size}
    if p.suffix == ".csv":
        import pandas as pd

        meta["rows"] = len(pd.read_csv(p))
    elif p.suffix == ".parquet":
        import pandas as pd

        d = pd.read_parquet(p)
        meta["rows"] = len(d)
        meta["columns"] = list(d.columns)
    manifest["artifacts"][name] = meta
(root / "phase2_artifact_manifest.json").write_text(
    json.dumps(manifest, indent=2), encoding="utf-8"
)
print(json.dumps(manifest, indent=2))
