"""Read-only status audit of the five EAQI final-model readiness gates.

This script does not ingest external data, call cloud services, train, or deploy.
"""

from __future__ import annotations

import hashlib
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

DATA = ROOT / "data"
OFFICIAL_TEMPLATE = DATA / "templates" / "official_station_reference"
EAC4_MANIFEST = (
    DATA / "staging/research/cams_eac4_reanalysis_feature_candidates_v1/manifest.json"
)
PIT_SUMMARY = (
    DATA / "processed/ml_multisource_v9/pit_readiness_audit/pit_readiness_summary.json"
)
EAC4_MODEL_DIR = (
    ROOT
    / "07_Machine_Learning/Models/research/eac4_reanalysis/8579b25d08844418a3356d1aa1dec21ec1d327ae590eaa60ec2092f44a9d8a7a"
)
CAMS_MODEL_DIR = ROOT / "07_Machine_Learning/Models/research/cams_global_forecast"
OUT = ROOT / "docs/reports/EAQI_FIVE_GATE_TRAINING_READINESS_2026-12-10.md"
JSON_OUT = ROOT / "docs/reports/EAQI_FIVE_GATE_TRAINING_READINESS_2026-12-10.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    manifest = json.loads(EAC4_MANIFEST.read_text(encoding="utf-8"))
    pit = json.loads(PIT_SUMMARY.read_text(encoding="utf-8"))
    eac4_release = evaluate_training_release("eac4_reanalysis_research")
    operational_release = evaluate_training_release("operational_forecast")
    eac4_candidate = inspect_candidate_manifest(
        "data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/manifest.json",
        task="research_reanalysis",
    )

    all_data_files = [p for p in DATA.rglob("*") if p.is_file()]
    provider_like = [
        str(p.relative_to(ROOT))
        for p in all_data_files
        if any(
            token in str(p.relative_to(DATA)).lower()
            for token in ("chmesr", "eeaa", "official_station")
        )
        and "templates" not in str(p.relative_to(DATA)).lower()
    ]
    inventory_template = OFFICIAL_TEMPLATE / "station_inventory.template.csv"
    measurements_template = OFFICIAL_TEMPLATE / "measurements.template.csv"
    template_line_counts = {
        "station_inventory_template_lines": len(
            inventory_template.read_text(encoding="utf-8").splitlines()
        )
        if inventory_template.exists()
        else None,
        "measurements_template_lines": len(
            measurements_template.read_text(encoding="utf-8").splitlines()
        )
        if measurements_template.exists()
        else None,
    }

    eac4_models = (
        sorted(str(p.relative_to(ROOT)) for p in EAC4_MODEL_DIR.glob("*.joblib"))
        if EAC4_MODEL_DIR.exists()
        else []
    )
    cams_models = (
        sorted(str(p.relative_to(ROOT)) for p in CAMS_MODEL_DIR.rglob("*.joblib"))
        if CAMS_MODEL_DIR.exists()
        else []
    )

    official_data_received = bool(provider_like)
    pit_ready = int(pit.get("pit_ready_rows", 0))
    total_panel_rows = int(pit.get("total_panel_rows_non_additive", 0))

    status = {
        "generated_for_date": "2026-12-10",
        "authorization": {
            "chmesr_permission": "user_confirmed_in_chat",
            "eeaa_separate_permission": "not_required_per_user_confirmation",
            "authorization_document_reviewed_in_workspace": False,
        },
        "gate_1_official_data_receipt": {
            "status": "BLOCKED_NO_OFFICIAL_RELEASE_FILES_FOUND"
            if not official_data_received
            else "REVIEW_REQUIRED",
            "provider_named_files_outside_templates": provider_like,
            "data_file_count": len(all_data_files),
            "template_line_counts": template_line_counts,
        },
        "gate_2_qa_calibration": {
            "status": "BLOCKED_NO_OFFICIAL_MEASUREMENTS_OR_QA_PACKAGE",
            "qa_package_available": False,
            "calibration_package_available": False,
        },
        "gate_3_station_and_geography_qualification": {
            "status": "BLOCKED_NO_OFFICIAL_STATION_INVENTORY",
            "station_inventory_available": False,
            "representativeness_27_governorates_qualified": False,
            "existing_openaq_is_not_national_station_truth": True,
        },
        "gate_4_point_in_time_forecast_features": {
            "status": "BLOCKED",
            "registered_panels": int(pit.get("registered_panels_audited", 0)),
            "non_additive_panel_rows": total_panel_rows,
            "pit_ready_rows": pit_ready,
            "reason": "No source panel passes row-level provider/observation availability and response-bound run lineage; the reviewed CAMS Global forecast vintages are research pilot cohorts with maximum documented horizon of five days, while the product requires seven.",
        },
        "gate_5_freeze_and_train_final_operational_cohort": {
            "status": "BLOCKED_FOR_OPERATIONAL_MODEL",
            "eac4_research_release": eac4_release,
            "eac4_candidate": eac4_candidate,
            "operational_release": operational_release,
            "eac4_research_manifest_status": manifest.get("status"),
            "eac4_research_rows": manifest.get("row_summary", {}).get(
                "rows_after_lag_and_feature_completeness"
            ),
            "eac4_research_features": manifest.get("feature_count"),
            "eac4_research_target_semantics": manifest.get("target_semantics"),
            "eac4_research_point_in_time_verified": manifest.get(
                "point_in_time_features_verified"
            ),
            "existing_eac4_research_models": eac4_models,
            "existing_cams_forecast_research_models_count": len(cams_models),
            "research_models_exist_but_are_not_operational": True,
        },
        "overall_decision": "FINAL_OPERATIONAL_TRAINING_BLOCKED; EXISTING_RESEARCH_MODELS_AND_APPROVED_RESEARCH_COHORT_PRESENT",
        "non_actions": [
            "no provider request or email sent",
            "no external API/data download",
            "no model training or tuning",
            "no Databricks/Azure/paid cloud operation",
            "no production registry, ML Gold, deployment or inference scheduling",
            "no Git commit or push",
        ],
    }
    JSON_OUT.write_text(
        json.dumps(status, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# EAQI — Five-Gate Final Model Training Readiness",
        "",
        "**Execution:** read-only local audit, 10 Dec 2026.",
        "",
        "## Decision",
        "",
        "**Final operational seven-day model training remains blocked.** The CHMESR authorization is recorded as user-confirmed; the project workspace does not currently contain an official CHMESR/EEAA station data release or its QA/calibration package.",
        "",
        "## Gate results",
        "",
        "| Gate | Result | Evidence |",
        "|---|---|---|",
        f"| 1. Official station data received | **BLOCKED** | No CHMESR/EEAA-named provider files outside the empty intake templates. Files in data/: {len(all_data_files)}. |",
        "| 2. QA/QC and calibration | **BLOCKED** | No official measurement records or QA/calibration package available for review. |",
        "| 3. Station / 27-governorate qualification | **BLOCKED** | No official station inventory; OpenAQ is sparse station-point reference evidence, not national area truth. |",
        f"| 4. Forecast PIT feature qualification | **BLOCKED** | {pit.get('registered_panels_audited')} panels; {total_panel_rows:,} non-additive panel rows; {pit_ready:,} PIT-ready rows. |",
        "| 5. Freeze operational cohort and train | **BLOCKED** | No qualified station target cohort or seven-day PIT feature cohort. Do not combine EAC4 reanalysis labels with CAMS forecast outputs. |",
        "",
        "## What is already approved or complete",
        "",
        "- CHMESR permission: **user-confirmed**; separate EEAA permission is not required per user's clarification. The authorization document itself has not been reviewed in the workspace.",
        f"- EAC4 retrospective research cohort: **{eac4_release['status']}** for task eac4_reanalysis_research; {manifest.get('row_summary', {}).get('rows_after_lag_and_feature_completeness')} rows, {manifest.get('feature_count')} features, 27 governorates, 2024–2025, modeled reanalysis targets.",
        f"- Existing EAC4 research model artifacts: {len(eac4_models)} model files. They remain research-only and are not a future operational forecast.",
        f"- Existing CAMS Global Forecast research model artifacts: {len(cams_models)} model files across already approved research pilot/extension cohorts. They emulate CAMS output and are not validated against independent station ground truth.",
        "",
        "## Exact blocker to move forward",
        "",
        "The next required input is the actual CHMESR data release package: station inventory, PM2.5/PM10 measurements, averaging-period and timestamp definitions, quality flags, calibration/QA records, data dictionary and a reference to the CHMESR permission. Once received, use the intake templates and validator, then independently assess station representativeness and source-vintage/availability metadata.",
        "",
        "## Scope controls",
        "",
        "This audit did not send requests, download data, train models, access Databricks/Azure, deploy anything, write to a model registry, commit or push Git changes.",
        "",
        f"Machine-readable evidence: {JSON_OUT.relative_to(ROOT)}.",
    ]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "decision": status["overall_decision"],
                "official_data_received": official_data_received,
                "pit_ready_rows": pit_ready,
                "eac4_research_release": eac4_release["status"],
                "eac4_research_models": len(eac4_models),
                "cams_global_forecast_research_models": len(cams_models),
                "report": str(OUT),
                "json": str(JSON_OUT),
                "report_sha256": sha256(OUT),
                "json_sha256": sha256(JSON_OUT),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
