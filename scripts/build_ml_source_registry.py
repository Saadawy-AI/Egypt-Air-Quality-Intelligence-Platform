from __future__ import annotations
import hashlib
import json
from collections import Counter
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
DATA = ROOT / "data"
STAGING = DATA / "staging"
OUT_JSON = ROOT / "docs/reports/ML_SOURCE_REGISTRY_2026-12-10.json"
OUT_MD = ROOT / "docs/reports/ML_SOURCE_REGISTRY_2026-12-10.md"


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def read_json(p):
    try:
        x = json.loads(p.read_text(encoding="utf-8"))
        return x if isinstance(x, dict) else {"_value": x}
    except Exception as e:
        return {"_parse_error": str(e)}


def pick(d, *keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, "", [], {}):
            return v
    return None


def family(path, obj=None):
    p = str(path).lower().replace("\\", "/")
    blob = json.dumps(obj or {}, ensure_ascii=False, default=str).lower()
    # Path takes precedence: manifests may mention other products in caveats.
    if "cams_global_forecast" in p or "forecast_vintage" in p:
        return "CAMS Global Forecast"
    if "cams_global_analysis" in p:
        return "CAMS Global Analysis"
    if "cams_eac4" in p:
        return "CAMS EAC4 Reanalysis"
    if "openaq" in p:
        return "OpenAQ station observations"
    if "pm25_ml_feature_snapshot" in p or ("openaq" in blob and "feature" in blob):
        return "OpenAQ-derived PM2.5 feature snapshot"
    if (
        "/bronze/air_quality" in p
        or "/silver/air_quality" in p
        or "ml_live_forecast" in p
    ):
        return "Open-Meteo Air Quality / provider lineage pending"
    if "/bronze/weather" in p or "/silver/weather" in p or "open_meteo" in p:
        return "Open-Meteo Weather / provider lineage pending"
    if "capmas" in p or "geography" in p:
        return "CAPMAS geography reference"
    if "analytics" in p or "gold" in p or "aqi" in p:
        return "EAQI derived analytics"
    if "openaq" in blob or "ground_observation" in blob:
        return "OpenAQ station observations"
    if "cams-global-reanalysis-eac4" in blob or "eac4" in blob:
        return "CAMS EAC4 Reanalysis"
    return "Unclassified / mixed"


def role(src):
    s = src.lower()
    if "openaq" in s:
        return (
            "Independent station observations / validation",
            "Observed measurements; coverage and sensor QA restrict supported geography and pollutants.",
        )
    if "eac4" in s:
        return (
            "Retrospective modeled reanalysis research",
            "Not ground truth; not operational predictors without historical issue-time availability proof.",
        )
    if "global forecast" in s:
        return (
            "Forecast-vintage research / provider benchmark",
            "Forecast output, not independent truth; issue-time availability and spatial coverage must be qualified.",
        )
    if "global analysis" in s:
        return (
            "Analysis-only research",
            "Analysis is not a forecast vintage; the one-day pilot is not a training cohort.",
        )
    if "open-meteo" in s:
        return (
            "Operational provider input / baseline candidate",
            "Current response is not a historical vintage; provider model/run and retrieval lineage must be verified.",
        )
    if "capmas" in s:
        return (
            "Spatial reference / geography",
            "Boundary reference, not pollutant measurements or target labels.",
        )
    if "derived" in s:
        return (
            "Derived analytics / product output",
            "Trace through source lineage; do not assume target semantics.",
        )
    return (
        "Unclassified research or pipeline artifact",
        "Inspect schema and lineage before ML use.",
    )


def summarize_manifest(p, obj):
    rel = p.relative_to(ROOT).as_posix()
    src = family(rel, obj)
    r, c = role(src)
    fs = [x for x in p.parent.rglob("*") if x.is_file()]
    return {
        "dataset_path": p.parent.relative_to(ROOT).as_posix(),
        "manifest_path": rel,
        "manifest_sha256": digest(p),
        "source_family": src,
        "dataset_name": pick(obj, "dataset_name", "dataset", "name", "source"),
        "source_cohort": pick(obj, "source_cohort", "source_cohorts", "cohort"),
        "status": pick(obj, "status", "qualification_status", "dataset_status")
        or "MANIFEST_PRESENT_STATUS_UNSPECIFIED",
        "target_semantics": pick(
            obj, "target_semantics", "label_semantics", "measurement_semantics"
        ),
        "period_start": pick(
            obj,
            "period_start_utc",
            "start_utc",
            "date_start_utc",
            "time_min_utc",
            "target_min_utc",
        ),
        "period_end": pick(
            obj,
            "period_end_utc",
            "end_utc",
            "date_end_utc",
            "time_max_utc",
            "target_max_utc",
        ),
        "rows_or_timestamps": pick(
            obj,
            "row_count",
            "rows",
            "valid_source_records",
            "retained_observation_variants",
            "total_native_timestamps",
            "timestamp_count",
        ),
        "native_cadence": pick(obj, "native_cadence", "cadence", "source_interval"),
        "variables": pick(obj, "variables", "feature_columns", "pollutants"),
        "provider": pick(obj, "provider", "source", "dataset"),
        "retrieved_at_utc": pick(
            obj, "retrieved_at_utc", "generated_at_utc", "observed_at_utc"
        ),
        "training_approved": pick(obj, "training_approved", "training_approval"),
        "point_in_time_verified": pick(
            obj,
            "point_in_time_features_verified",
            "point_in_time_eligible",
            "pit_eligible",
            "availability_time_utc_verified",
        ),
        "artifact_files": len(fs),
        "artifact_bytes": sum(x.stat().st_size for x in fs),
        "role": r,
        "qualification_caveat": c,
        "manifest_keys": sorted(obj.keys()),
    }


def summarize_path(p, layer):
    fs = [x for x in p.rglob("*") if x.is_file()] if p.is_dir() else [p]
    src = family(p.relative_to(ROOT).as_posix())
    r, c = role(src)
    return {
        "dataset_path": p.relative_to(ROOT).as_posix(),
        "source_family": src,
        "status": "NO_DATASET_MANIFEST_REQUIRES_LINEAGE_REVIEW",
        "storage_layer": layer,
        "artifact_files": len(fs),
        "artifact_bytes": sum(x.stat().st_size for x in fs),
        "role": r,
        "qualification_caveat": c,
    }


def main():
    records = []
    errors = []
    assets = []
    unmanifested = []
    for p in sorted(STAGING.rglob("manifest.json")):
        obj = read_json(p)
        if "_parse_error" in obj:
            errors.append(
                {"path": p.relative_to(ROOT).as_posix(), "error": obj["_parse_error"]}
            )
        else:
            records.append(summarize_manifest(p, obj))
    research = STAGING / "research"
    if research.exists():
        for p in sorted(research.iterdir()):
            if p.is_dir() and not any(p.rglob("manifest.json")):
                unmanifested.append(summarize_path(p, "staging/research"))
    for p in sorted(STAGING.iterdir()):
        if p.is_file() and p.name != ".gitkeep":
            assets.append(summarize_path(p, "staging"))
    for layer in ("bronze", "processed", "analytics", "reference"):
        base = DATA / layer
        if base.exists():
            for p in sorted(base.iterdir()):
                if p.name != ".gitkeep":
                    assets.append(summarize_path(p, layer))
    counts = Counter(x["source_family"] for x in records)
    statuses = Counter(str(x["status"]) for x in records)
    result = {
        "registry_name": "EAQI Multi-Source ML Data Source Registry",
        "registry_version": "1.2",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": [
            "all data/staging/**/manifest.json",
            "unmanifested first-level data/staging/research folders",
            "top-level data/bronze, processed, analytics and reference assets",
        ],
        "manifest_dataset_count": len(records),
        "manifest_parse_errors": errors,
        "source_family_counts": dict(sorted(counts.items())),
        "manifest_status_counts": dict(sorted(statuses.items())),
        "manifest_datasets": records,
        "unmanifested_staging_folders": unmanifested,
        "pipeline_and_reference_assets": assets,
        "hierarchy_note": "Parent cohort manifests and child monthly manifests may describe overlapping artifacts; counts and bytes across records are not additive.",
        "non_inclusion": [
            "data/checkpoints, logs, caches, credentials, certificates and environment files excluded.",
            "Databricks/Unity Catalog remote tables not queried in this local-only build.",
            "Inventory does not certify ML eligibility.",
        ],
        "global_ml_policy": {
            "keep_target_semantics_separate": True,
            "station_observations_only_where_qualified": True,
            "reanalysis_is_not_ground_truth": True,
            "forecast_products_are_not_ground_truth": True,
            "operational_predictors_require_availability_time_lte_forecast_origin": True,
            "no_random_row_split": True,
            "no_silent_interpolation_or_cross_source_target_imputation": True,
            "production_release_requires_separate_approval": True,
        },
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )
    lines = [
        "# EAQI Multi-Source ML Data Source Registry — 2026-12-10",
        "",
        f"- Generated: {result['generated_at_utc']}",
        f"- Manifest-backed datasets: {len(records)}",
        f"- Unmanifested top-level research folders: {len(unmanifested)}",
        f"- Manifest parse errors: {len(errors)}",
        "",
        "## Source families",
        "",
        "| Family | Manifest records |",
        "|---|---:|",
    ]
    lines += [f"| {k} | {v} |" for k, v in sorted(counts.items())]
    lines += [
        "",
        "## Manifest-backed datasets",
        "",
        "| Dataset path | Family | Status | Period | Rows / timestamps | PIT |",
        "|---|---|---|---|---:|---|",
    ]
    for x in records:
        period = f"{x.get('period_start') or 'n/a'} → {x.get('period_end') or 'n/a'}"
        lines.append(
            f"| {x['dataset_path']} | {x['source_family']} | {x['status']} | {period} | {x.get('rows_or_timestamps') or 'n/a'} | {x.get('point_in_time_verified') if x.get('point_in_time_verified') is not None else 'not established'} |"
        )
    lines += [
        "",
        "## Unmanifested staging folders",
        "",
        "| Path | Family | Files | Bytes |",
        "|---|---|---:|---:|",
    ]
    lines += [
        f"| {x['dataset_path']} | {x['source_family']} | {x['artifact_files']} | {x['artifact_bytes']} |"
        for x in unmanifested
    ]
    lines += [
        "",
        "## Pipeline and reference assets",
        "",
        "| Path | Family | Layer | Files | Bytes |",
        "|---|---|---|---:|---:|",
    ]
    lines += [
        f"| {x['dataset_path']} | {x['source_family']} | {x['storage_layer']} | {x['artifact_files']} | {x['artifact_bytes']} |"
        for x in assets
    ]
    lines += [
        "",
        "## Eligibility rules",
        "",
        "- Keep station observations, reanalysis, forecast output, analysis fields and derived AQI products as distinct semantic cohorts.",
        "- Operational predictors require verified availability no later than forecast origin; valid time alone is insufficient.",
        "- Forecasts and reanalysis are not independent ground truth.",
        "- No silent interpolation, cross-source target imputation, random row split or untracked source substitution.",
        "- Report metrics by cohort, pollutant, horizon, geography and source availability.",
        "- This is an inventory, not training/deployment/Databricks/ML Gold approval.",
        "",
        "## Scope limitations",
        "",
        "- Local filesystem only; Databricks/Unity Catalog was not queried.",
        "- Checkpoints, logs, caches, credentials, certificates and environment files were excluded.",
        "- Parent and child manifests may overlap; artifact totals must not be summed.",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print("SOURCE_REGISTRY_BUILD_SUCCESS")
    print(
        f"MANIFEST_DATASETS={len(records)}; UNMANIFESTED_STAGING={len(unmanifested)}; PIPELINE_ASSETS={len(assets)}; PARSE_ERRORS={len(errors)}"
    )
    print(
        "SOURCE_FAMILIES="
        + json.dumps(dict(sorted(counts.items())), ensure_ascii=False)
    )
    print(
        "UNMANIFESTED="
        + json.dumps([x["dataset_path"] for x in unmanifested], ensure_ascii=False)
    )


if __name__ == "__main__":
    main()
