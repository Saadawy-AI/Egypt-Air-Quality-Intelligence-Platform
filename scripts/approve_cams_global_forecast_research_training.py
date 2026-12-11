from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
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
DATA_DIR = (
    ROOT
    / "data/staging/research/cams_global_forecast_vintage_pilot_20261110_20261117_v3"
)
MANIFEST = DATA_DIR / "manifest.json"
APPROVAL = (
    ROOT
    / "07_Machine_Learning/Training/training_release_approval_cams_global_forecast.json"
)


def main() -> None:
    if APPROVAL.exists():
        raise FileExistsError(f"Refusing to overwrite existing approval: {APPROVAL}")
    payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
    required = {
        "period_start_utc": "2026-11-10",
        "period_end_utc": "2026-11-17",
        "initialization_cycles_utc": ["00:00", "12:00"],
        "lead_hours_requested": [0, 24, 48],
    }
    for key, expected in required.items():
        if payload.get(key) != expected:
            raise RuntimeError(f"Manifest scope mismatch for {key}")
    if len(payload.get("artifacts", [])) != 8:
        raise RuntimeError("Expected eight daily artifacts before approving training")
    digest = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    approval = {
        "approval_schema_version": "1.0",
        "status": "approved",
        "approved_by": "Muhammad Mostafa Saadawy",
        "approved_at_utc": datetime.now(timezone.utc).isoformat(),
        "approval_reference": "Explicit user authorization in ChatGPT conversation on 2026-12-10: continue the CAMS Global Forecast research pilot and train/deliver a model.",
        "approved_tasks": ["cams_global_forecast_research"],
        "dataset_manifest_path": "data/staging/research/cams_global_forecast_vintage_pilot_20261110_20261117_v3/manifest.json",
        "dataset_manifest_sha256": digest,
        "source_cohorts": ["cams_global_atmospheric_composition_forecasts"],
        "period_utc": ["2026-11-10", "2026-11-17"],
        "forecast_cycles_utc": ["00:00", "12:00"],
        "forecast_leads_hours": [0, 24, 48],
        "targets": ["PM25", "PM10"],
        "feature_set_version": "cams_global_forecast_initial_state_met_v1",
        "training_scope": "Research-only supervised surrogate models for CAMS forecast output at +24h and +48h, separate PM2.5 and PM10 targets.",
        "restrictions": [
            "CAMS model outputs are not independent ground-monitor truth.",
            "No mixing with the approved CAMS EAC4 reanalysis cohort.",
            "No production deployment, model registry write, ML Gold publication, or scheduled inference.",
            "Operational point-in-time eligibility remains false until provider run availability/publication timestamps are verified.",
            "The pilot period is short and does not support seasonal or national operational performance claims.",
        ],
    }
    APPROVAL.parent.mkdir(parents=True, exist_ok=True)
    APPROVAL.write_text(json.dumps(approval, indent=2), encoding="utf-8")
    print("CAMS_GLOBAL_FORECAST_RESEARCH_APPROVAL_CREATED")
    print(f"MANIFEST_SHA256={digest}")
    print(f"APPROVAL={APPROVAL}")


if __name__ == "__main__":
    main()
