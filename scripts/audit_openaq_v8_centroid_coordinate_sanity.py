"""Offline centroid-distance sanity audit for OpenAQ source coordinates.

This is an anomaly screen only, not a polygon assignment or coordinate-correction
step. It reads the frozen live API artifact and historical v8 PM2.5 station panel.
"""

from __future__ import annotations

import json
from collections import Counter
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

from ingestion.utils.openaq_coordinate_quality import (  # noqa: E402
    assess_openaq_location_coordinates,
)

RUN_REF = "openaq_live_20261210T140401Z_0c86160c"
RUN_PATH = (
    ROOT / "data/staging/openaq_live_ingestion" / RUN_REF / "normalized_records.json"
)
HISTORICAL_PATH = ROOT / "data/processed/ml_multisource_v8/openaq_station_pm25.parquet"
OUT_DIR = ROOT / "data/processed/ml_multisource_v8/openaq_spatial_qa"
CSV_PATH = OUT_DIR / "centroid_coordinate_sanity.csv"
SUMMARY_PATH = OUT_DIR / "centroid_coordinate_sanity_summary.json"
REPORT_PATH = ROOT / "docs/reports/OPENAQ_V8_CENTROID_COORDINATE_SANITY_2026-12-10.md"


def main() -> None:
    historical = pq.read_table(HISTORICAL_PATH).to_pandas()
    grouped = historical.groupby(
        ["location_id", "station_id", "latitude", "longitude"],
        dropna=False,
        sort=True,
    )
    rows = []
    for key, group in grouped:
        location_id, sensor_id, latitude, longitude = key
        labels = Counter(
            str(value).strip()
            for value in group["governorate"].dropna()
            if str(value).strip()
        )
        label = labels.most_common(1)[0][0] if labels else None
        assessment = assess_openaq_location_coordinates(
            {"coordinates": {"latitude": latitude, "longitude": longitude}},
            label,
        )
        rows.append(
            {
                "dataset_scope": "historical_pm25_station_panel",
                "location_id": str(location_id),
                "sensor_id": str(sensor_id),
                "pollutant": "PM25",
                "source_rows": len(group),
                "governorate_metadata_mode": label,
                "governorate_metadata_values": ";".join(sorted(labels)),
                **assessment,
            }
        )

    run = json.loads(RUN_PATH.read_text(encoding="utf-8"))
    events = run.get("records")
    if not isinstance(events, list):
        raise RuntimeError("Frozen OpenAQ live run has no records list.")
    for record in events:
        metadata = (
            record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
        )
        data = record.get("data") if isinstance(record.get("data"), dict) else {}
        assessment = assess_openaq_location_coordinates(
            {
                "coordinates": {
                    "latitude": record.get("latitude"),
                    "longitude": record.get("longitude"),
                }
            },
            record.get("governorate"),
        )
        rows.append(
            {
                "dataset_scope": "live_openaq_api_v3_run",
                "location_id": str(metadata.get("location_id") or ""),
                "sensor_id": str(metadata.get("sensor_id") or ""),
                "pollutant": str(data.get("pollutant") or "").upper(),
                "source_rows": 1,
                "governorate_metadata_mode": record.get("governorate"),
                "governorate_metadata_values": record.get("governorate"),
                **assessment,
            }
        )

    frame = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_csv(CSV_PATH, index=False)

    historical_frame = frame.loc[
        frame["dataset_scope"].eq("historical_pm25_station_panel")
    ]
    live_frame = frame.loc[frame["dataset_scope"].eq("live_openaq_api_v3_run")]

    def weighted_status_counts(source: pd.DataFrame) -> dict[str, int]:
        return {
            str(status): int(
                source.loc[source["status"].eq(status), "source_rows"].sum()
            )
            for status in sorted(source["status"].dropna().unique())
        }

    historical_suspect = historical_frame.loc[
        historical_frame["status"].eq("POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP")
    ]
    live_suspect = live_frame.loc[
        live_frame["status"].eq("POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP")
    ]
    summary = {
        "status": "OPENAQ_CENTROID_COORDINATE_SANITY_AUDIT_COMPLETE",
        "historical_panel_rows": int(historical_frame["source_rows"].sum()),
        "historical_location_sensor_coordinate_groups": len(historical_frame),
        "historical_status_weighted_rows": weighted_status_counts(historical_frame),
        "historical_suspect_sensors": sorted(
            historical_suspect["sensor_id"].unique().tolist()
        ),
        "historical_suspect_rows": int(historical_suspect["source_rows"].sum()),
        "live_event_rows": len(live_frame),
        "live_status_event_counts": {
            str(key): int(value)
            for key, value in live_frame["status"].value_counts().to_dict().items()
        },
        "live_suspect_sensor_ids": sorted(live_suspect["sensor_id"].unique().tolist()),
        "live_suspect_event_count": len(live_suspect),
        "source_coordinates_modified": False,
        "coordinate_axis_swaps_applied": 0,
        "governorate_assignments_modified": False,
        "point_to_area_joins": 0,
        "labels_promoted": 0,
    }
    SUMMARY_PATH.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# OpenAQ v8 Coordinate Centroid Sanity Audit — 2026-12-10",
        "",
        "## Method and limitations",
        "",
        "- Offline centroid-distance anomaly screen over the frozen historical PM2.5 panel and the seven-record live OpenAQ run.",
        "- Compares source latitude/longitude fields with the declared governorate centroid, then computes a reversed-axis diagnostic.",
        "- The threshold is an 80 km centroid-distance anomaly threshold inherited from the existing bounded governorate-fallback logic; it is not a regulatory spatial acceptance criterion.",
        "- This is not a point-in-polygon assignment and does not replace the CAPMAS geometry audit.",
        "- No coordinates, labels or source artifacts were changed.",
        "",
        "## Results",
        "",
    ]
    lines.extend(f"- {key}: {value}" for key, value in summary.items())
    lines += [
        "",
        "## Historical suspect group",
        "",
    ]
    for row in historical_suspect.to_dict(orient="records"):
        lines += [
            f"- Location {row['location_id']} / sensor {row['sensor_id']}: "
            f"{row['source_rows']:,} rows; raw coordinates "
            f"latitude={row['reported_latitude']}, longitude={row['reported_longitude']}; "
            f"distance to Cairo centroid in original order "
            f"{row['declared_governorate_centroid_distance_km']} km; "
            f"reversed-axis distance {row['reversed_axis_declared_centroid_distance_km']} km.",
        ]
    lines += [
        "",
        "## Decision",
        "",
        "**Keep sensor 2003558 / location 352828 quarantined for spatial use.** "
        "The potential axis inversion is a high-priority anomaly signal, not authority to modify coordinates. "
        "The ingestion pipeline now attaches this diagnostic status to future normalized latest-measurement events.",
        "",
        f"Detailed CSV: {CSV_PATH.relative_to(ROOT).as_posix()}.",
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": summary["status"],
                "summary": summary,
                "report": str(REPORT_PATH),
                "csv": str(CSV_PATH),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
