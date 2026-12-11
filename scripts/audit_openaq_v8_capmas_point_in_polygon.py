"""Offline audit of live OpenAQ station coordinates against CAPMAS 2017 polygons.

No API requests, Kafka writes, source reassignment, training or model fitting.
"""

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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

from ml.evaluation.openaq_spatial_qa import (  # noqa: E402
    normalize_governorate_name,
    point_in_capmas_governorates,
)

RUN_REF = "openaq_live_20261210T140401Z_0c86160c"
RUN_PATH = (
    ROOT / "data/staging/openaq_live_ingestion" / RUN_REF / "normalized_records.json"
)
CAPMAS_PATH = (
    ROOT / "data/processed/ml_multisource_v8/capmas_governorate_dimension.parquet"
)
V8_MANIFEST = ROOT / "data/processed/ml_multisource_v8/panel_manifest.json"
OUT_DIR = ROOT / "data/processed/ml_multisource_v8/openaq_spatial_qa"
CSV_PATH = OUT_DIR / "live_openaq_capmas_point_in_polygon.csv"
SUMMARY_PATH = OUT_DIR / "spatial_qa_summary.json"
REPORT_PATH = (
    ROOT / "docs/reports/OPENAQ_V8_CAPMAS_POINT_IN_POLYGON_AUDIT_2026-12-10.md"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    run = json.loads(RUN_PATH.read_text(encoding="utf-8"))
    records = run.get("records")
    if not isinstance(records, list) or len(records) != 7:
        raise RuntimeError("Expected the frozen seven-record OpenAQ live run artifact.")

    polygons_frame = pq.read_table(CAPMAS_PATH).to_pandas()
    if len(polygons_frame) != 27:
        raise RuntimeError(
            f"Expected 27 CAPMAS governorates, found {len(polygons_frame)}."
        )
    governorates = polygons_frame.to_dict(orient="records")
    manifest = json.loads(V8_MANIFEST.read_text(encoding="utf-8"))
    panel_meta = manifest["panels"]["capmas_governorate_dimension"]
    if sha256(CAPMAS_PATH) != panel_meta["sha256"]:
        raise RuntimeError("CAPMAS polygon file does not match the v8 panel manifest.")

    rows = []
    for record in records:
        metadata = (
            record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
        )
        data = record.get("data") if isinstance(record.get("data"), dict) else {}
        result = point_in_capmas_governorates(
            record.get("longitude"), record.get("latitude"), governorates
        )
        # Diagnostic only: test the reversed axis order without replacing source coordinates.
        swapped_result = point_in_capmas_governorates(
            record.get("latitude"), record.get("longitude"), governorates
        )
        polygon_names = [item["governorate_name"] for item in result["matches"]]
        swapped_polygon_names = [
            item["governorate_name"] for item in swapped_result["matches"]
        ]
        metadata_governorate = str(record.get("governorate") or "")
        metadata_match = (
            normalize_governorate_name(metadata_governorate)
            == normalize_governorate_name(polygon_names[0])
            if len(polygon_names) == 1
            else False
        )
        swapped_metadata_match = (
            normalize_governorate_name(metadata_governorate)
            == normalize_governorate_name(swapped_polygon_names[0])
            if len(swapped_polygon_names) == 1
            else False
        )
        if result["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH" and metadata_match:
            axis_order_diagnostic = "ORIGINAL_AXIS_ORDER_MATCHES_METADATA"
        elif (
            swapped_result["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH"
            and swapped_metadata_match
        ):
            axis_order_diagnostic = "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP"
        else:
            axis_order_diagnostic = "UNRESOLVED_ORIGINAL_AND_REVERSED_AXIS_CHECKS"
        rows.append(
            {
                "run_ref": RUN_REF,
                "location_id": str(metadata.get("location_id") or ""),
                "location_name": metadata.get("location_name"),
                "sensor_id": str(metadata.get("sensor_id") or ""),
                "pollutant": str(data.get("pollutant") or "").upper(),
                "value": data.get("value"),
                "unit": data.get("unit"),
                "valid_time_utc": record.get("timestamp"),
                "latitude": result["latitude"],
                "longitude": result["longitude"],
                "pipeline_governorate": metadata_governorate,
                "capmas_match_status": result["match_status"],
                "capmas_match_count": result["match_count"],
                "capmas_governorate_code": (
                    result["matches"][0]["governorate_code"]
                    if len(result["matches"]) == 1
                    else None
                ),
                "capmas_governorate_name": (
                    polygon_names[0] if len(polygon_names) == 1 else None
                ),
                "pipeline_governorate_matches_capmas": metadata_match,
                "reversed_axis_capmas_match_status": swapped_result["match_status"],
                "reversed_axis_capmas_governorate": (
                    swapped_polygon_names[0]
                    if len(swapped_polygon_names) == 1
                    else None
                ),
                "reversed_axis_governorate_matches_metadata": swapped_metadata_match,
                "axis_order_diagnostic": axis_order_diagnostic,
                "spatial_predicate": result["spatial_predicate"],
                "coordinate_order": result["coordinate_order"],
                "capmas_reference_invalid_geometry_count": result[
                    "invalid_reference_geometry_count"
                ],
                "capmas_invalid_geometry_bbox_overlap_count": result[
                    "invalid_reference_geometry_bbox_overlap_count"
                ],
                "source_response_lineage_present": bool(
                    metadata.get("source_response_lineage_json")
                ),
                "decision": (
                    "REFERENCE_SPATIAL_MATCH_ONLY_NOT_A_LABEL"
                    if result["match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH"
                    and metadata_match
                    else "HOLD_SPATIAL_ASSIGNMENT_REQUIRES_REVIEW"
                ),
            }
        )

    frame = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_csv(CSV_PATH, index=False)

    counts = {
        "live_events": len(frame),
        "capmas_governorate_polygons": len(governorates),
        "unique_locations": int(frame["location_id"].nunique()),
        "unique_sensors": int(frame["sensor_id"].nunique()),
        "unique_pipeline_governorates": int(frame["pipeline_governorate"].nunique()),
        "unique_polygon_matches": int(
            frame["capmas_match_status"].eq("UNIQUE_POINT_IN_POLYGON_MATCH").sum()
        ),
        "no_polygon_match": int(
            frame["capmas_match_status"].eq("NO_POLYGON_MATCH").sum()
        ),
        "multiple_polygon_matches": int(
            frame["capmas_match_status"].eq("MULTIPLE_POLYGON_MATCHES").sum()
        ),
        "invalid_reference_geometries_in_capmas_reference": int(
            frame["capmas_reference_invalid_geometry_count"].max()
        ),
        "invalid_reference_geometry_bbox_overlap_events": int(
            frame["capmas_invalid_geometry_bbox_overlap_count"].gt(0).sum()
        ),
        "blocked_invalid_reference_geometry_overlap_events": int(
            frame["capmas_match_status"]
            .eq("BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP")
            .sum()
        ),
        "pipeline_governorate_matches_polygon": int(
            frame["pipeline_governorate_matches_capmas"].sum()
        ),
        "pipeline_governorate_polygon_mismatches": int(
            (
                (frame["capmas_match_status"] == "UNIQUE_POINT_IN_POLYGON_MATCH")
                & ~frame["pipeline_governorate_matches_capmas"]
            ).sum()
        ),
        "potential_latitude_longitude_axis_swap_events": int(
            frame["axis_order_diagnostic"]
            .eq("POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP")
            .sum()
        ),
        "labels_promoted": 0,
        "point_measurements_joined_to_governorate_areas": 0,
    }
    summary = {
        "status": "OPENAQ_CAPMAS_POINT_IN_POLYGON_AUDIT_COMPLETE",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_run_ref": RUN_REF,
        "capmas_panel_sha256": panel_meta["sha256"],
        "capmas_panel_file_sha256": sha256(CAPMAS_PATH),
        "spatial_predicate": "shapely geometry.covers(point)",
        "coordinate_order": "Point(longitude, latitude); GeoJSON x=longitude, y=latitude",
        "governorate_name_comparison": "Unicode NFKC + casefold + whitespace normalization; no translation or fuzzy matching",
        "counts": counts,
        "decisions": {
            "label_promotion": False,
            "station_point_to_governorate_area_join": False,
            "automatic_nearest_centroid_fallback": False,
        },
    }
    SUMMARY_PATH.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# OpenAQ v8 vs CAPMAS 2017 Point-in-Polygon Audit — 2026-12-10",
        "",
        "## Method",
        "",
        "- Offline spatial audit of the seven frozen OpenAQ live events; no API or Kafka operation.",
        "- Coordinates interpreted as longitude/latitude and checked against all 27 CAPMAS 2017 GeoJSON polygons.",
        "- Predicate: covers, so points exactly on polygon boundaries count as matches.",
        "- No nearest-centroid fallback, fuzzy name mapping, polygon repair or arbitrary resolution of multiple matches.",
        "- Two CAPMAS reference polygons are invalid due to self-intersections. They are not repaired; a point is blocked only if its coordinate falls inside an invalid polygon bounding box, as exact membership there cannot be certified.",
        "- CAPMAS Parquet SHA-256 verified against the v8 panel manifest.",
        "",
        "## Results",
        "",
    ]
    lines.extend(f"- {key}: {value:,}" for key, value in counts.items())
    lines += [
        "",
        "## Event-level assignments",
        "",
        "| Location | Sensor | Pollutant | Coordinates (lon, lat) | Pipeline governorate | CAPMAS match | Reversed-axis match | Axis diagnostic | Decision |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['location_id']} | {row['sensor_id']} | {row['pollutant']} "
            f"| {row['longitude']}, {row['latitude']} | {row['pipeline_governorate']} "
            f"| {row['capmas_governorate_name'] or row['capmas_match_status']} "
            f"| {row['reversed_axis_capmas_governorate'] or row['reversed_axis_capmas_match_status']} "
            f"| {row['axis_order_diagnostic']} | {row['decision']} |"
        )
    lines += [
        "",
        "## Interpretation",
        "",
        "- This audit establishes only whether a reported coordinate falls inside one CAPMAS 2017 governorate polygon. It does not verify the physical accuracy of the sensor coordinates, the sensor's regulatory status, measurement calibration, averaging interval or temporal representativeness.",
        "- A unique polygon match and metadata-name agreement are necessary spatial QA checks, not sufficient grounds for label promotion.",
        "- Station-point observations remain point support. They must not be silently treated as governorate-area averages or joined as area-wide labels.",
        "- If a point falls outside or inside multiple polygons, it remains unresolved; no nearest-centroid fallback is permitted.",
        "- A reversed-axis check is diagnostic only. If swapped coordinate order yields a unique polygon matching the metadata governorate while original order does not, the source coordinate is flagged as a potential axis swap; it is not silently corrected.",
        "",
        "## Decision",
        "",
        "No station observations are promoted to ML labels and no point-to-governorate-area join is performed.",
        "",
        f"Detailed CSV: {CSV_PATH.relative_to(ROOT).as_posix()}.",
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": summary["status"],
                "counts": counts,
                "report": str(REPORT_PATH),
                "csv": str(CSV_PATH),
                "summary": str(SUMMARY_PATH),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
