from pathlib import Path
import json

R = Path(__file__).resolve().parents[2] / "data/staging/research"
checks = []
f = R / "cams_eac4_additional_single_level_2024/manifest.json"
m = json.loads(f.read_text(encoding="utf-8"))
months = m.get("months", [])
checks.append(
    {
        "cohort": "2024_single_monthly",
        "months": len(months),
        "all_months_passed": len(months) == 12
        and all(x.get("validation") == "PASSED" for x in months),
        "timestamps": sum(x.get("timestamp_count", 0) for x in months),
        "expected_timestamps": sum(
            x.get("expected_timestamp_count", 0) for x in months
        ),
        "missing": sum(x.get("missing_timestamps", 0) for x in months),
        "duplicates": sum(bool(x.get("duplicate_timestamps")) for x in months),
        "variables": sorted(months[0]["variables"]) if months else [],
    }
)
for cohort in [
    "cams_eac4_additional_single_annual_2025",
    "cams_eac4_additional_gases_annual_2025",
]:
    m = json.loads((R / cohort / "manifest.json").read_text(encoding="utf-8"))
    vars = m.get("variables", {})
    checks.append(
        {
            "cohort": cohort,
            "validation": m.get("validation"),
            "timestamps": m.get("timestamp_count"),
            "expected_timestamps": m.get("expected_timestamp_count"),
            "missing": m.get("missing_timestamps"),
            "duplicates": m.get("duplicate_timestamps"),
            "variables": {
                k: {
                    "finite": v.get("finite_values"),
                    "shape": v.get("shape"),
                    "units": v.get("units"),
                }
                for k, v in vars.items()
            },
        }
    )
out = {
    "status": "RESEARCH_STAGING_DATA_QUALITY_REVIEW",
    "checks": checks,
    "limitations": [
        "CAMS EAC4 is reanalysis, not observed ground truth or an operational forecast.",
        "Model-level-60 gases are mixing ratios, not surface concentrations.",
        "No training, Gold publication, or production approval is implied.",
    ],
}
(R / "cams_eac4_additional_variables_manifest_audit_2024_2025.json").write_text(
    json.dumps(out, indent=2), encoding="utf-8"
)
print(json.dumps(out, indent=2))
