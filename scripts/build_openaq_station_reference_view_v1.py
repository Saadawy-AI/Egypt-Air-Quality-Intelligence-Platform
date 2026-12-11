"""Create a lossless OpenAQ PM2.5/PM10 station-reference view from v9.

Offline only: no API, Kafka, Airflow, cloud, model fitting, or source-panel write.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import pandas as pd
import pyarrow.parquet as pq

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

from ml.evaluation.openaq_reference_view import (  # noqa: E402
    build_openaq_reference_view,
    normalize_pollutant,
)

V9 = ROOT / "data/processed/ml_multisource_v9"
PANEL_MANIFEST = V9 / "panel_manifest.json"
BRONZE_NAME = "openaq_measurements_bronze"
STATION_NAME = "openaq_station_pm25"
SPATIAL_AUDIT = (
    ROOT
    / "data/processed/ml_multisource_v8/openaq_spatial_qa/historical_station_panel_spatial_audit.csv"
)
SPATIAL_AUDIT_REPORT = (
    ROOT / "docs/reports/OPENAQ_V8_HISTORICAL_STATION_SPATIAL_AUDIT_2026-12-10.md"
)
OUTPUT = V9 / "openaq_station_reference_v3"
REPORT = ROOT / "docs/reports/OPENAQ_STATION_REFERENCE_VIEW_V3_2026-12-10.md"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_and_verify_panel(manifest: dict, panel_name: str) -> tuple[Path, dict]:
    metadata = manifest["panels"].get(panel_name)
    if not isinstance(metadata, dict):
        raise RuntimeError(f"Required v9 source panel is not registered: {panel_name}")
    path = ROOT / metadata["file"]
    if not path.is_file():
        raise RuntimeError(f"Registered v9 source panel is missing: {path}")
    actual_sha = sha256(path)
    if actual_sha != metadata.get("sha256"):
        raise RuntimeError(
            f"Source panel checksum mismatch for {panel_name}: "
            f"expected={metadata.get('sha256')} actual={actual_sha}"
        )
    if path.stat().st_size != metadata.get("bytes"):
        raise RuntimeError(f"Source panel byte-size mismatch for {panel_name}")
    if pq.ParquetFile(path).metadata.num_rows != metadata.get("rows"):
        raise RuntimeError(f"Source panel row-count mismatch for {panel_name}")
    return path, metadata


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError(f"Refusing to overwrite existing derived view: {OUTPUT}")
    if not PANEL_MANIFEST.is_file():
        raise RuntimeError(f"v9 panel manifest is missing: {PANEL_MANIFEST}")

    v9_manifest = json.loads(PANEL_MANIFEST.read_text(encoding="utf-8"))
    bronze_path, bronze_meta = resolve_and_verify_panel(v9_manifest, BRONZE_NAME)
    station_path, station_meta = resolve_and_verify_panel(v9_manifest, STATION_NAME)
    registry_sha = sha256(PANEL_MANIFEST)
    if not SPATIAL_AUDIT.is_file() or not SPATIAL_AUDIT_REPORT.is_file():
        raise RuntimeError(
            "Verified historical CAPMAS point-in-polygon evidence is missing."
        )
    spatial_audit_sha = sha256(SPATIAL_AUDIT)
    spatial_audit = pd.read_csv(SPATIAL_AUDIT)
    if spatial_audit.duplicated(["station_id", "location_id"]).any():
        raise RuntimeError(
            "Historical spatial audit has duplicate station/location keys."
        )

    bronze = pq.read_table(bronze_path).to_pandas()
    historical = pq.read_table(station_path).to_pandas()
    view, summary = build_openaq_reference_view(bronze, historical, spatial_audit)
    summary["spatial_evidence_path"] = SPATIAL_AUDIT.relative_to(ROOT).as_posix()
    summary["spatial_evidence_sha256"] = spatial_audit_sha
    summary["spatial_evidence_report"] = SPATIAL_AUDIT_REPORT.relative_to(
        ROOT
    ).as_posix()

    OUTPUT.mkdir(parents=True, exist_ok=False)
    parquet_path = OUTPUT / "openaq_pm25_pm10_reference_event_groups.parquet"
    csv_path = OUTPUT / "openaq_pm25_pm10_reference_event_groups.csv"
    summary_path = OUTPUT / "reference_view_summary.json"
    manifest_path = OUTPUT / "artifact_manifest.json"

    view.to_parquet(parquet_path, index=False, compression="zstd")
    view.to_csv(csv_path, index=False, encoding="utf-8")
    summary.update(
        {
            "source_bronze_panel_rows": int(len(bronze)),
            "source_historical_station_panel_rows": int(len(historical)),
            "source_bronze_panel_sha256": bronze_meta["sha256"],
            "source_historical_station_panel_sha256": station_meta["sha256"],
            "source_registry_sha256": registry_sha,
            "built_at_utc": datetime.now(timezone.utc).isoformat(),
            "decision_counts": (
                {
                    str(key): int(value)
                    for key, value in view["decision"].value_counts().items()
                }
                if not view.empty
                else {}
            ),
            "pollutant_variable_rows": {
                str(key): int(value)
                for key, value in bronze.assign(
                    _target=bronze["pollutant_code"].map(normalize_pollutant)
                )["_target"]
                .value_counts(dropna=True)
                .items()
            },
        }
    )
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )

    artifact_entries = {}
    for name, artifact in (
        ("openaq_pm25_pm10_reference_event_groups.parquet", parquet_path),
        ("openaq_pm25_pm10_reference_event_groups.csv", csv_path),
        ("reference_view_summary.json", summary_path),
    ):
        artifact_entries[name] = {
            "path": artifact.relative_to(ROOT).as_posix(),
            "bytes": artifact.stat().st_size,
            "sha256": sha256(artifact),
        }
    artifact_manifest = {
        "schema_version": "1.0",
        "artifact_type": "derived_station_reference_view",
        "source_panel_version": "v9",
        "source_registry_path": PANEL_MANIFEST.relative_to(ROOT).as_posix(),
        "source_registry_sha256": registry_sha,
        "source_evidence_artifacts": {
            "historical_station_point_in_polygon_audit": {
                "path": SPATIAL_AUDIT.relative_to(ROOT).as_posix(),
                "sha256": spatial_audit_sha,
                "report": SPATIAL_AUDIT_REPORT.relative_to(ROOT).as_posix(),
            }
        },
        "source_panels": {
            BRONZE_NAME: {
                "path": bronze_path.relative_to(ROOT).as_posix(),
                "rows": bronze_meta["rows"],
                "sha256": bronze_meta["sha256"],
            },
            STATION_NAME: {
                "path": station_path.relative_to(ROOT).as_posix(),
                "rows": station_meta["rows"],
                "sha256": station_meta["sha256"],
            },
        },
        "grouping_grain": [
            "station_id",
            "location_id",
            "pollutant_code",
            "valid_time_utc",
        ],
        "unit_policy": "Normalize string aliases only; no physical unit conversion.",
        "source_policy": {
            "source_panels_mutated": False,
            "source_rows_deleted": 0,
            "conflicts_resolved": 0,
            "labels_promoted": 0,
            "operational_pit_eligibility": False,
        },
        "artifacts": artifact_entries,
        "generated_at_utc": summary["built_at_utc"],
    }
    manifest_path.write_text(
        json.dumps(artifact_manifest, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )

    lines = [
        "# OpenAQ PM2.5/PM10 Lossless Station Reference View v3 — 2026-12-10",
        "",
        "## Scope and controls",
        "",
        "- Offline, versioned derived view built from SHA-256/row-count-verified v9 OpenAQ Bronze and historical station panels.",
        "- Spatial qualification uses the separately audited historical CAPMAS 2017 point-in-polygon artifact, matched by station/location and verified by its source report.",
        "- A verified original-axis polygon match can clear a missing free-text governorate label for coordinate QA only; it does not approve sensor quality or label use.",
        "- The sensor 2003558/location 352828 group remains blocked because the original-axis point is unresolved against an invalid reference geometry and reversed-axis diagnostics indicate a possible axis swap.",
        "- Grouping grain: sensor/station ID × location ID × pollutant × UTC event time.",
        "- Repeated Kafka copies are represented as counts and retained offset/hash/source-record lists; original Bronze events remain unchanged.",
        "- Different values or units at the same station/time are retained as variants and flagged as conflicts; no value is selected.",
        "- Unit normalization harmonizes text aliases only. No physical unit conversion is performed.",
        "- PM1, temperature, relative humidity and particle-count events are excluded from the PM2.5/PM10 particulate reference view; they remain in the raw Bronze source panel.",
        "- Every group is non-label and non-operational by construction. No source availability or station QA approval is inferred.",
        "",
        "## Results",
        "",
    ]
    for key, value in summary.items():
        if key == "decision_counts" or key == "pollutant_variable_rows":
            continue
        lines.append(
            f"- {key}: {value:,}" if isinstance(value, int) else f"- {key}: {value}"
        )
    lines += ["", "### Decision counts", ""]
    for key, value in summary["decision_counts"].items():
        lines.append(f"- {key}: {value:,}")
    lines += [
        "",
        "### Pollutant coverage",
        "",
    ]
    for key, value in summary["pollutant_variable_rows"].items():
        lines.append(f"- {key}: {value:,} variable rows")
    lines += [
        "",
        "## Interpretation",
        "",
        "- A repeated Bronze row or Kafka offset is transport/retrieval history, not an independent environmental observation.",
        "- Station-time conflicts are preserved as multi-value event groups and quarantined for future supervised evaluation.",
        "- The previously identified potential axis-inversion group remains held for coordinate review; source coordinates are unchanged.",
        "- Missing governorate text is no longer treated as a spatial failure where the independent original-axis CAPMAS point-in-polygon audit establishes a unique Cairo polygon match; all such observations still require sensor QA.",
        "- The recent low-cost PM2.5 event remains a reference candidate only. It is not an approved label or regulatory-grade ground truth.",
        "- Exact response retrieval lineage does not prove provider publication/availability time. Operational PIT eligibility remains false.",
        "- No point observation is converted into a governorate-area label.",
        "",
        "## Artifacts",
        "",
        f"- {parquet_path.relative_to(ROOT).as_posix()}",
        f"- {csv_path.relative_to(ROOT).as_posix()}",
        f"- {summary_path.relative_to(ROOT).as_posix()}",
        f"- {manifest_path.relative_to(ROOT).as_posix()}",
        "",
        "## Non-actions",
        "",
        "- No OpenAQ/Open-Meteo API request or Kafka publication.",
        "- No source panel mutation, row deletion, or conflict resolution.",
        "- No model training/tuning, Databricks/Azure job, paid compute, registry/ML Gold, deployment, Git commit or push.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "OPENAQ_STATION_REFERENCE_VIEW_V3_COMPLETE",
                "summary": summary,
                "output": str(OUTPUT),
                "report": str(REPORT),
                "artifact_manifest": artifact_manifest,
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
