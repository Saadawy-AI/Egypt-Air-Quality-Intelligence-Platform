"""Audit duplicate OpenAQ observation identities across Bronze and station reference panels.

Offline-only QA: reads v9 local panels and does not remove or mutate any rows.
"""

from __future__ import annotations

import json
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

V9 = ROOT / "data/processed/ml_multisource_v9"
BRONZE = V9 / "openaq_measurements_bronze.parquet"
STATION = V9 / "openaq_station_pm25.parquet"
OUT = V9 / "openaq_dedup_audit"
CSV = OUT / "bronze_pm25_duplicate_groups.csv"
SUMMARY = OUT / "dedup_summary.json"
REPORT = ROOT / "docs/reports/OPENAQ_V9_MEASUREMENT_DEDUP_AUDIT_2026-12-10.md"


def normalize_unit(value: object) -> str:
    raw = str(value or "").strip().casefold().replace("μ", "µ")
    normalized = raw.replace(" ", "").replace("³", "3")
    aliases = {
        "µg/m3": "ug/m3",
        "μg/m3": "ug/m3",
        "ug/m3": "ug/m3",
        "µg/m³": "ug/m3",
        "ugm-3": "ug/m3",
    }
    return aliases.get(normalized, normalized)


def main() -> None:
    bronze = pq.read_table(BRONZE).to_pandas()
    station = pq.read_table(STATION).to_pandas()

    bronze_pm25 = bronze.loc[
        bronze["pollutant_code"]
        .astype(str)
        .str.upper()
        .isin({"PM25", "PM2.5", "PM2_5"})
    ].copy()
    station_pm25 = station.loc[
        station["pollutant_code"]
        .astype(str)
        .str.upper()
        .isin({"PM25", "PM2.5", "PM2_5"})
    ].copy()

    for frame in (bronze_pm25, station_pm25):
        frame["station_id_norm"] = frame["station_id"].astype(str)
        frame["event_time_norm"] = pd.to_datetime(
            frame["valid_time_utc"], utc=True, errors="coerce"
        ).astype("string")
        frame["unit_norm"] = frame["unit"].map(normalize_unit)
        frame["value_norm"] = pd.to_numeric(
            frame["value_standardized"], errors="coerce"
        ).round(8)

    key = ["station_id_norm", "event_time_norm", "value_norm", "unit_norm"]
    bronze_counts = (
        bronze_pm25.groupby(key, dropna=False)
        .agg(
            bronze_variable_rows=("source_record_id", "size"),
            bronze_distinct_offsets=("kafka_offset", "nunique"),
            bronze_raw_response_hashes=("raw_sha256", "nunique"),
        )
        .reset_index()
    )
    station_counts = (
        station_pm25.groupby(key, dropna=False)
        .agg(
            station_panel_rows=("event_identity", "size"),
            station_event_identities=("event_identity", "nunique"),
        )
        .reset_index()
    )
    combined = bronze_counts.merge(station_counts, on=key, how="left")
    combined["station_panel_rows"] = (
        combined["station_panel_rows"].fillna(0).astype(int)
    )
    combined["station_event_identities"] = (
        combined["station_event_identities"].fillna(0).astype(int)
    )
    combined["exact_identity_in_station_panel"] = combined["station_panel_rows"] > 0
    combined["bronze_duplicate"] = combined["bronze_variable_rows"] > 1
    combined["historical_station_duplicate"] = combined["station_panel_rows"] > 1

    suspect_sensor = combined.loc[combined["station_id_norm"].eq("2003558")]
    exact_match_groups = combined.loc[combined["exact_identity_in_station_panel"]]
    bronze_duplicate_groups = combined.loc[combined["bronze_duplicate"]]
    summary = {
        "status": "OPENAQ_V9_DEDUP_AUDIT_COMPLETE",
        "bronze_panel_total_variable_rows": len(bronze),
        "bronze_pm25_variable_rows": len(bronze_pm25),
        "historical_station_panel_pm25_rows": len(station_pm25),
        "bronze_pm25_unique_measurement_grains": len(bronze_counts),
        "bronze_pm25_duplicate_groups": len(bronze_duplicate_groups),
        "bronze_pm25_duplicate_variable_rows_beyond_one": int(
            (bronze_duplicate_groups["bronze_variable_rows"] - 1).sum()
        ),
        "bronze_pm25_grains_matching_historical_station_panel": len(exact_match_groups),
        "bronze_pm25_rows_matching_historical_station_panel": int(
            exact_match_groups["bronze_variable_rows"].sum()
        ),
        "station_panel_duplicate_groups": int(
            station_counts["station_panel_rows"].gt(1).sum()
        ),
        "suspect_sensor_2003558_bronze_pm25_rows": int(
            suspect_sensor["bronze_variable_rows"].sum()
        ),
        "suspect_sensor_2003558_distinct_measurement_grains": len(suspect_sensor),
        "suspect_sensor_2003558_exact_station_panel_match_rows": int(
            suspect_sensor.loc[
                suspect_sensor["exact_identity_in_station_panel"],
                "bronze_variable_rows",
            ].sum()
        ),
        "source_files_modified": False,
        "deduplication_applied": False,
        "rows_removed": 0,
        "labels_promoted": 0,
    }

    OUT.mkdir(parents=True, exist_ok=True)
    combined.to_csv(CSV, index=False)
    SUMMARY.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    details = suspect_sensor.to_dict(orient="records")
    lines = [
        "# OpenAQ v9 Measurement Deduplication Audit — 2026-12-10",
        "",
        "## Method",
        "",
        "- Compare Bronze PM2.5 variable rows with the historical station PM2.5 panel using station/sensor ID, UTC event time, standardized numeric value and normalized equivalent unit spelling.",
        "- Unit normalization harmonizes string aliases such as µg/m³ and ug/m3 only; it does not convert between different physical units.",
        "- Audit duplicate grains and exact measurement-key matches without mutating source data.",
        "",
        "## Results",
        "",
    ]
    lines.extend(
        f"- {key}: {value:,}" if isinstance(value, int) else f"- {key}: {value}"
        for key, value in summary.items()
    )
    lines += [
        "",
        "## Sensor 2003558 / location 352828",
        "",
        "| Event time (UTC) | Value | Unit | Bronze copies | Distinct Kafka offsets | Raw response hashes | Historical station-panel matches |",
        "|---|---:|---|---:|---:|---:|---:|",
    ]
    for item in details:
        lines.append(
            f"| {item['event_time_norm']} | {item['value_norm']} | {item['unit_norm']} "
            f"| {item['bronze_variable_rows']} | {item['bronze_distinct_offsets']} "
            f"| {item['bronze_raw_response_hashes']} | {item['station_panel_rows']} |"
        )
    lines += [
        "",
        "## Interpretation",
        "",
        "- Repeated Kafka copies of the same station/event/value are not independent measurements. They should not be counted as additional supervision or independent validation samples.",
        "- Exact station/event/value matches in the station PM2.5 panel indicate the Bronze copies refer to an already represented observation. Exact retrieval evidence on the newest copy improves provenance but does not create a new event-time observation.",
        "- The v9 panel is left unchanged. Any deduplication should be performed in a versioned downstream view using a declared event-identity policy and retaining all source offsets/hashes as provenance.",
        "",
        "## Decision",
        "",
        "**No rows were deleted or removed from the panel. Do not promote duplicate/latest Bronze copies as additional labels. Quarantine the suspect spatially mislocated sensor group until its coordinate order is independently verified.**",
        "",
        f"Detailed groups: {CSV.relative_to(ROOT).as_posix()}.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": summary["status"],
                "summary": summary,
                "csv": str(CSV),
                "report": str(REPORT),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
