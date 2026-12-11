"""Run canonical adapter, PIT readiness and artifact integrity audits for v9."""

import os
import runpy
from pathlib import Path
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ["EAQI_MULTISOURCE_PANEL_OUTPUT"] = "data/processed/ml_multisource_v9"
os.environ["EAQI_CANONICAL_ADAPTER_REPORT"] = (
    "docs/reports/ML_MULTI_SOURCE_CANONICAL_ADAPTER_AUDIT_V9_2026-12-10.md"
)
os.environ["EAQI_PIT_READINESS_REPORT"] = (
    "docs/reports/ML_MULTI_SOURCE_PIT_READINESS_AUDIT_V9_2026-12-10.md"
)

adapter = runpy.run_path(str(ROOT / "scripts/build_multisource_canonical_adapters.py"))
adapter_summary = adapter["audit"]()

pit = runpy.run_path(str(ROOT / "scripts/audit_multisource_pit_readiness.py"))
pit_summary = pit["run_audit"]()

os.environ["EAQI_MULTISOURCE_PANEL_OUTPUT"] = "data/processed/ml_multisource_v9"
runpy.run_path(
    str(ROOT / "scripts/verify_canonical_adapter_parquet.py"), run_name="__main__"
)

print(
    {
        "adapter_panels": adapter_summary["source_panels"],
        "canonical_records": adapter_summary["canonical_records"],
        "pit_panels": pit_summary["registered_panels_audited"],
        "pit_ready_rows": pit_summary["pit_ready_rows"],
        "missing_registry_panels": pit_summary["missing_registry_panels"],
    }
)
