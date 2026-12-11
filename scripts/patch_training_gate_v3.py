from pathlib import Path

p = Path("scripts/train_cams_global_forecast_research_models_v3.py")
s = p.read_text(encoding="utf-8")
s = s.replace("import json\n", "import hashlib\nimport json\n", 1)
s = s.replace(
    'REPORT = ROOT / "docs/reports/ML_CAMS_GLOBAL_FORECAST_PILOT_MODEL_20261210.md"\n',
    'REPORT = ROOT / "docs/reports/ML_CAMS_GLOBAL_FORECAST_PILOT_MODEL_20261210.md"\nAPPROVAL_FILE = ROOT / "07_Machine_Learning/Training/training_release_approval_cams_global_forecast.json"\n',
)
marker = "\ndef main():\n"
gate = r"""
def verify_training_approval():
    manifest_path = DATA_DIR / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("Forecast-vintage manifest is missing")
    manifest_bytes = manifest_path.read_bytes()
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    manifest = json.loads(manifest_bytes)
    if manifest.get("period_start_utc") != "2026-11-10" or manifest.get("period_end_utc") != "2026-11-17":
        raise RuntimeError("Forecast cohort period does not match the approved scope")
    if manifest.get("initialization_cycles_utc") != ["00:00", "12:00"]:
        raise RuntimeError("Forecast cycles do not match the approved scope")
    if manifest.get("lead_hours_requested") != [0, 24, 48]:
        raise RuntimeError("Forecast leads do not match the approved scope")
    if len(manifest.get("artifacts", [])) != 8:
        raise RuntimeError("Expected eight daily raw forecast artifacts")
    for artifact in manifest["artifacts"]:
        for file_key, hash_key in [("zip_file", "zip_sha256"), ("netcdf_file", "netcdf_sha256")]:
            artifact_path = DATA_DIR / artifact[file_key]
            if not artifact_path.is_file():
                raise RuntimeError(f"Missing immutable source artifact: {artifact_path.name}")
            actual = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
            if actual != artifact[hash_key]:
                raise RuntimeError(f"Source artifact checksum mismatch: {artifact_path.name}")
    if not APPROVAL_FILE.is_file():
        raise RuntimeError("Separate CAMS Global Forecast research approval file is missing")
    approval = json.loads(APPROVAL_FILE.read_text(encoding="utf-8"))
    if approval.get("status") != "approved":
        raise RuntimeError("CAMS Global Forecast training approval is not approved")
    if "cams_global_forecast_research" not in approval.get("approved_tasks", []):
        raise RuntimeError("Approval does not authorize CAMS Global Forecast research training")
    if approval.get("dataset_manifest_sha256") != manifest_sha:
        raise RuntimeError("Approval is not bound to this exact forecast manifest")
    if approval.get("period_utc") != ["2026-11-10", "2026-11-17"]:
        raise RuntimeError("Approval period does not match the forecast manifest")
    if approval.get("targets") != ["PM25", "PM10"]:
        raise RuntimeError("Approval targets do not match the training targets")
    return manifest_sha, approval

"""
s = s.replace(marker, "\n" + gate + marker, 1)
s = s.replace(
    "    OUT.mkdir(parents=True, exist_ok=False)\n    frame, coverage = build_rows()\n",
    "    manifest_sha, approval = verify_training_approval()\n    OUT.mkdir(parents=True, exist_ok=False)\n    frame, coverage = build_rows()\n",
)
s = s.replace(
    '        "cohort_id": COHORT_ID,\n',
    '        "cohort_id": COHORT_ID,\n        "source_manifest_sha256": manifest_sha,\n        "approval_reference": approval.get("approval_reference"),\n',
    1,
)
p.write_text(s, encoding="utf-8")
print("TRAINING_APPROVAL_GATE_ADDED")
