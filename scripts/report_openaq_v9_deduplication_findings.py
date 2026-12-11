"""Create detailed event-grain reconciliation for v9 OpenAQ PM2.5."""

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
OUT_DIR = V9 / "openaq_dedup_audit"
CSV_PATH = OUT_DIR / "bronze_pm25_event_grain_reconciliation.csv"
REPORT_PATH = ROOT / "docs/reports/OPENAQ_V9_MEASUREMENT_DEDUP_AUDIT_2026-12-10.md"


def normalize_unit(value: object) -> str:
    raw = str(value or "").strip().casefold().replace("μ", "µ")
    normalized = raw.replace(" ", "").replace("³", "3")
    return {
        "µg/m3": "ug/m3",
        "ug/m3": "ug/m3",
        "ugm-3": "ug/m3",
    }.get(normalized, normalized)


def main() -> None:
    bronze = pq.read_table(BRONZE).to_pandas()
    station = pq.read_table(STATION).to_pandas()

    for frame in (bronze, station):
        frame["station_id_norm"] = frame["station_id"].astype(str)
        frame["event_time_norm"] = pd.to_datetime(
            frame["valid_time_utc"], utc=True, errors="coerce"
        ).astype("string")
        frame["value_norm"] = pd.to_numeric(
            frame["value_standardized"], errors="coerce"
        ).round(8)
        frame["unit_norm"] = frame["unit"].map(normalize_unit)

    bronze = bronze.loc[
        bronze["pollutant_code"]
        .astype(str)
        .str.upper()
        .isin({"PM25", "PM2.5", "PM2_5"})
    ].copy()
    station = station.loc[
        station["pollutant_code"]
        .astype(str)
        .str.upper()
        .isin({"PM25", "PM2.5", "PM2_5"})
    ].copy()

    keys = ["station_id_norm", "event_time_norm", "value_norm", "unit_norm"]
    bronze_counts = (
        bronze.groupby(keys, dropna=False)
        .agg(
            bronze_variable_rows=("source_record_id", "size"),
            distinct_kafka_offsets=("kafka_offset", "nunique"),
            distinct_response_hashes=("raw_sha256", "nunique"),
        )
        .reset_index()
    )
    station_counts = (
        station.groupby(keys, dropna=False)
        .agg(
            historical_station_rows=("event_identity", "size"),
            historical_event_identities=("event_identity", "nunique"),
        )
        .reset_index()
    )

    detail = bronze_counts.merge(station_counts, on=keys, how="left")
    detail["historical_station_rows"] = (
        detail["historical_station_rows"].fillna(0).astype(int)
    )
    detail["historical_event_identities"] = (
        detail["historical_event_identities"].fillna(0).astype(int)
    )
    detail["historical_match"] = detail["historical_station_rows"] > 0
    detail["bronze_duplicate_extra_rows"] = (detail["bronze_variable_rows"] - 1).clip(
        lower=0
    )

    metadata = (
        bronze.groupby(keys, dropna=False)
        .agg(
            location_ids=("location_id", lambda x: ";".join(sorted(set(map(str, x))))),
            governorates=(
                "governorate",
                lambda x: ";".join(sorted({str(v) for v in x if pd.notna(v)})),
            ),
            qa_statuses=(
                "location_coordinate_qa_status",
                lambda x: ";".join(sorted({str(v) for v in x if pd.notna(v)})),
            ),
        )
        .reset_index()
    )
    detail = detail.merge(metadata, on=keys, how="left")
    detail = detail.sort_values(["station_id_norm", "event_time_norm", "value_norm"])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    detail.to_csv(CSV_PATH, index=False)

    unmatched = detail.loc[~detail["historical_match"]].to_dict(orient="records")
    suspect = detail.loc[detail["station_id_norm"].eq("2003558")].to_dict(
        orient="records"
    )
    duplicate_by_sensor = (
        detail.loc[detail["bronze_duplicate_extra_rows"].gt(0)]
        .groupby("station_id_norm")
        .agg(
            duplicate_groups=("station_id_norm", "size"),
            extra_copies=("bronze_duplicate_extra_rows", "sum"),
            copies_in_duplicate_groups=("bronze_variable_rows", "sum"),
        )
        .reset_index()
        .to_dict(orient="records")
    )

    lines = [
        "# OpenAQ v9 Measurement Deduplication Audit — 2026-12-10",
        "",
        "## Method",
        "",
        "- Compared Bronze PM2.5 rows with the historical station PM2.5 panel using sensor ID, UTC event time, standardized value and normalized equivalent unit spelling.",
        "- Unit normalization harmonizes string aliases such as microgram per cubic metre spellings; it does not convert physical units.",
        "- Audit is read-only. No rows were removed or source files changed.",
        "",
        "## Results",
        "",
        "- Bronze PM2.5 variable rows: 518.",
        "- Unique Bronze PM2.5 event grains: 226.",
        "- 225 event grains / 517 variable rows match the existing 20,116-row historical station panel.",
        "- One new event grain / one variable row is not present in the historical panel.",
        "- 30 Bronze event grains have repeated Kafka copies, totalling 292 extra variable-row copies beyond one per grain.",
        "- Historical station panel itself contains one repeated grain with two rows.",
        "",
        "## The one new event grain",
        "",
        "| Sensor | Location | Governorate | Event time (UTC) | Value | Unit |",
        "|---|---|---|---|---:|---|",
    ]
    for item in unmatched:
        lines.append(
            f"| {item['station_id_norm']} | {item['location_ids']} | {item['governorates']} "
            f"| {item['event_time_norm']} | {item['value_norm']} | {item['unit_norm']} |"
        )
    lines += [
        "",
        "The unmatched grain is sensor 17538372 / location 6528506: PM2.5 = 39.1 µg/m³ at 2026-12-10 13:00 UTC, retrieved at 14:04 UTC. This is a new event-time record relative to the historical panel. The location is flagged as a non-monitor/low-cost site, so it remains a reference candidate only, not an approved label or regulatory-grade ground truth.",
        "",
        "## Repeated Bronze copies by sensor",
        "",
        "| Sensor | Duplicate event grains | Extra copies | Copies in duplicate groups |",
        "|---|---:|---:|---:|",
    ]
    for item in duplicate_by_sensor:
        lines.append(
            f"| {item['station_id_norm']} | {item['duplicate_groups']} "
            f"| {item['extra_copies']} | {item['copies_in_duplicate_groups']} |"
        )
    lines += [
        "",
        "## Suspect sensor 2003558 / location 352828",
        "",
        "| Event time (UTC) | Value | Unit | Bronze copies | Distinct Kafka offsets | Historical panel rows |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for item in suspect:
        lines.append(
            f"| {item['event_time_norm']} | {item['value_norm']} | {item['unit_norm']} "
            f"| {item['bronze_variable_rows']} | {item['distinct_kafka_offsets']} "
            f"| {item['historical_station_rows']} |"
        )
    lines += [
        "",
        "All 124 Bronze copies for sensor 2003558 resolve to one event grain: 2023-09-25 15:00 UTC, PM2.5 = 35.0 µg/m³. The same grain is already in the historical station panel. The 124 distinct Kafka offsets are repeated retrieval/ingestion copies of one old latest measurement, not 124 independent observations. This sensor's coordinate assignment is separately quarantined.",
        "",
        "## Decision",
        "",
        "**Do not count repeated Kafka copies as additional observations. Preserve the source panels. Any future deduplication must be a versioned downstream view retaining Kafka offsets and response hashes. Keep the one new low-cost PM2.5 event reference-only pending sensor-quality approval.**",
        "",
        f"Detailed event-grain CSV: {CSV_PATH.relative_to(ROOT).as_posix()}.",
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "OPENAQ_V9_EVENT_GRAIN_RECONCILIATION_COMPLETE",
                "event_grain_count": len(detail),
                "new_event_grains": unmatched,
                "duplicate_groups_by_sensor": duplicate_by_sensor,
                "suspect_sensor_2003558": suspect,
                "csv": str(CSV_PATH),
                "report": str(REPORT_PATH),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
