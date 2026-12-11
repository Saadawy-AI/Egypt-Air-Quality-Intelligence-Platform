"""Read-only ML data-release preflight; this command never trains a model."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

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

from ml.training.training_gate import (  # noqa: E402
    evaluate_training_release,
    inspect_candidate_manifest,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--task",
        choices=(
            "operational_forecast",
            "research_reanalysis",
            "openaq_hourly_observation",
        ),
        default="operational_forecast",
    )
    parser.add_argument(
        "--manifest",
        default="data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/manifest.json",
    )
    parser.add_argument("--approval", default=None)
    args = parser.parse_args()

    candidate = inspect_candidate_manifest(args.manifest, task=args.task)
    release = evaluate_training_release(args.task, approval_path=args.approval)
    result = {
        "preflight_version": "1.0",
        "training_executed": False,
        "task": args.task,
        "candidate": candidate,
        "release_authorization": release,
        "overall_status": (
            "READY_FOR_TRAINING"
            if candidate["status"] == "READY_FOR_APPROVAL_REVIEW"
            and release["status"] == "APPROVED"
            else "BLOCKED"
        ),
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["overall_status"] == "READY_FOR_TRAINING" else 2


if __name__ == "__main__":
    raise SystemExit(main())
