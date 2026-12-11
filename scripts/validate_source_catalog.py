"""Validate and summarize the EAQI multi-source ingestion catalog."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    from ingestion.sources.catalog import (
        SourceCatalogError,
        build_ingestion_readiness_summary,
        load_source_catalog,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json-out", type=Path, help="Optional path for a JSON readiness summary."
    )
    args = parser.parse_args()

    try:
        catalog = load_source_catalog()
        summary = build_ingestion_readiness_summary(catalog)
    except SourceCatalogError as exc:
        parser.error(str(exc))

    print(f"Catalog version: {summary['catalog_version']}")
    print(f"Registered source families: {summary['source_count']}")
    print(f"Implemented runtime clients: {summary['implemented_runtime_clients']}")
    print(
        "Operational predictors / training labels eligible: "
        f"{summary['operational_predictor_eligible_sources']} / "
        f"{summary['training_label_eligible_sources']}"
    )
    print("Runtime status counts:")
    for status, count in summary["runtime_status_counts"].items():
        print(f"  {status}: {count}")

    for route in summary["routes"]:
        print(
            f"- {route['source_id']}: {route['route_status']} "
            f"(blockers={len(route['blockers'])})"
        )

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"JSON summary: {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
