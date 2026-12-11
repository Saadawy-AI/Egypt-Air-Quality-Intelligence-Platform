"""Run canonical adapter, PIT readiness and artifact integrity audits for v7."""

import os
import runpy

os.environ["EAQI_MULTISOURCE_PANEL_OUTPUT"] = "data/processed/ml_multisource_v7"
os.environ["EAQI_CANONICAL_ADAPTER_REPORT"] = (
    "docs/reports/ML_MULTI_SOURCE_CANONICAL_ADAPTER_AUDIT_V7_2026-12-10.md"
)
os.environ["EAQI_PIT_READINESS_REPORT"] = (
    "docs/reports/ML_MULTI_SOURCE_PIT_READINESS_AUDIT_V7_2026-12-10.md"
)

adapter = runpy.run_path("scripts/build_multisource_canonical_adapters.py")
adapter_summary = adapter["audit"]()

pit = runpy.run_path("scripts/audit_multisource_pit_readiness.py")
pit_summary = pit["run_audit"]()

os.environ["EAQI_MULTISOURCE_PANEL_OUTPUT"] = "data/processed/ml_multisource_v7"
runpy.run_path("scripts/verify_canonical_adapter_parquet.py", run_name="__main__")

print(
    {
        "adapter_panels": adapter_summary["source_panels"],
        "canonical_records": adapter_summary["canonical_records"],
        "pit_panels": pit_summary["registered_panels_audited"],
        "pit_ready_rows": pit_summary["pit_ready_rows"],
        "missing_registry_panels": pit_summary["missing_registry_panels"],
    }
)
