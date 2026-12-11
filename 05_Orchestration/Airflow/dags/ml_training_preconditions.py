"""Fail-closed preconditions for the manual ML training DAG (audit EAQI-005).

These are presence checks only. This module never interprets, grants or
weakens a training release approval: the authoritative decision belongs to
``07_Machine_Learning/Training/training_gate.py``, which must also run inside the training job
itself. If any precondition is missing, training is refused.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping

DEFAULT_GATE_PATH = "/opt/airflow/07_Machine_Learning/Training/training_gate.py"
DEFAULT_APPROVAL_PATH = (
    "/opt/airflow/07_Machine_Learning/Training/training_release_approval.json"
)


def verify_training_preconditions(
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Raise ``RuntimeError`` unless every training precondition is present."""
    env = os.environ if environ is None else environ

    if str(env.get("EAQI_ML_TRAINING_ENABLED", "")).strip().lower() != "true":
        raise RuntimeError(
            "ML training is disabled. Set EAQI_ML_TRAINING_ENABLED=true only after a "
            "signed training release approval exists."
        )

    job_id = str(env.get("DATABRICKS_ML_JOB_ID", "")).strip()
    if not job_id.isdigit():
        raise RuntimeError(
            "DATABRICKS_ML_JOB_ID must be the numeric ID of a pre-created, "
            "gate-guarded training job."
        )

    gate_path = Path(env.get("EAQI_TRAINING_GATE_PATH") or DEFAULT_GATE_PATH)
    if not gate_path.is_file():
        raise RuntimeError(
            f"Training gate is not deployed at {gate_path}; refusing to train."
        )

    approval_path = Path(
        env.get("EAQI_TRAINING_APPROVAL_PATH") or DEFAULT_APPROVAL_PATH
    )
    if not approval_path.is_file():
        raise RuntimeError(
            f"Training release approval is missing at {approval_path}; refusing to train."
        )
    try:
        approval = json.loads(approval_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(
            "Training release approval is unreadable or not valid JSON."
        ) from exc
    if not isinstance(approval, dict) or not approval:
        raise RuntimeError("Training release approval must be a non-empty JSON object.")

    return {
        "status": "preconditions_present",
        "databricks_job_id": int(job_id),
        "gate_path": str(gate_path),
        "approval_path": str(approval_path),
        "authoritative_decision": "07_Machine_Learning/Training/training_gate.py inside the training job",
    }
