"""Read-only PM2.5 station-time conflict audit across Bronze and historical station panels."""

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
CSV_PATH = OUT_DIR / "pm25_station_time_conflicts.csv"
SUMMARY_PATH = OUT_DIR / "station_time_conflict_summary.json"
REPORT_PATH = ROOT / "docs/reports/OPENAQ_V9_STATION_TIME_CONFLICT_AUDIT_2026-12-10.md"


def normalize_unit(value: object) -> str:
    raw = str(value or "").strip().casefold().replace("μ", "µ")
    normalized = raw.replace(" ", "").replace("³", "3")
    return {"µg/m3": "ug/m3", "ug/m3": "ug/m3", "ugm-3": "ug/m3"}.get(
        normalized, normalized
    )


def prepare(path, source_name: str) -> pd.DataFrame:
    frame = pq.read_table(path).to_pandas()
    frame = frame.loc[
        frame["pollutant_code"].astype(str).str.upper().isin({"PM25", "PM2.5", "PM2_5"})
    ].copy()
    frame["source_panel"] = source_name
    frame["station_id_norm"] = frame["station_id"].astype(str)
    frame["event_time_norm"] = pd.to_datetime(
        frame["valid_time_utc"], utc=True, errors="coerce"
    ).astype("string")
    frame["value_norm"] = pd.to_numeric(
        frame["value_standardized"], errors="coerce"
    ).round(8)
    frame["unit_norm"] = frame["unit"].map(normalize_unit)
    return frame


def aggregate_station_time(frame: pd.DataFrame, prefix: str) -> pd.DataFrame:
    grouped = frame.groupby(
        ["station_id_norm", "event_time_norm"], dropna=False, sort=True
    )
    rows = []
    for (station_id, event_time), group in grouped:
        values = sorted(
            {float(value) for value in group["value_norm"].dropna().tolist()}
        )
        units = sorted(
            {str(value) for value in group["unit_norm"].dropna().tolist() if value}
        )
        rows.append(
            {
                "station_id_norm": station_id,
                "event_time_norm": event_time,
                f"{prefix}_rows": len(group),
                f"{prefix}_distinct_values": values,
                f"{prefix}_distinct_units": units,
                f"{prefix}_value_count": len(values),
                f"{prefix}_unit_count": len(units),
                f"{prefix}_has_internal_conflict": len(values) > 1 or len(units) > 1,
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    bronze = prepare(BRONZE, "bronze_pm25")
    station = prepare(STATION, "historical_station_pm25")
    bronze_agg = aggregate_station_time(bronze, "bronze")
    station_agg = aggregate_station_time(station, "station")
    combined = bronze_agg.merge(
        station_agg,
        on=["station_id_norm", "event_time_norm"],
        how="outer",
    )

    list_fields = [
        "bronze_distinct_values",
        "bronze_distinct_units",
        "station_distinct_values",
        "station_distinct_units",
    ]
    for field in list_fields:
        if field in combined.columns:
            combined[field] = combined[field].apply(
                lambda value: value if isinstance(value, list) else []
            )

    combined["bronze_rows"] = (
        combined.get("bronze_rows", pd.Series(dtype="Int64")).fillna(0).astype(int)
    )
    combined["station_rows"] = (
        combined.get("station_rows", pd.Series(dtype="Int64")).fillna(0).astype(int)
    )
    combined["bronze_value_count"] = (
        combined.get("bronze_value_count", pd.Series(dtype="Int64"))
        .fillna(0)
        .astype(int)
    )
    combined["station_value_count"] = (
        combined.get("station_value_count", pd.Series(dtype="Int64"))
        .fillna(0)
        .astype(int)
    )
    combined["bronze_unit_count"] = (
        combined.get("bronze_unit_count", pd.Series(dtype="Int64"))
        .fillna(0)
        .astype(int)
    )
    combined["station_unit_count"] = (
        combined.get("station_unit_count", pd.Series(dtype="Int64"))
        .fillna(0)
        .astype(int)
    )
    combined["bronze_has_internal_conflict"] = (
        combined.get("bronze_has_internal_conflict", pd.Series(dtype="boolean"))
        .fillna(False)
        .astype(bool)
    )
    combined["station_has_internal_conflict"] = (
        combined.get("station_has_internal_conflict", pd.Series(dtype="boolean"))
        .fillna(False)
        .astype(bool)
    )

    def same_set(left: list, right: list) -> bool:
        return set(left) == set(right)

    combined["cross_source_value_set_match"] = combined.apply(
        lambda row: (
            row["bronze_rows"] > 0
            and row["station_rows"] > 0
            and same_set(row["bronze_distinct_values"], row["station_distinct_values"])
        ),
        axis=1,
    )
    combined["cross_source_value_set_conflict"] = combined.apply(
        lambda row: (
            row["bronze_rows"] > 0
            and row["station_rows"] > 0
            and not same_set(
                row["bronze_distinct_values"], row["station_distinct_values"]
            )
        ),
        axis=1,
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    combined.to_csv(CSV_PATH, index=False)

    bronze_conflicts = combined.loc[combined["bronze_has_internal_conflict"]]
    station_conflicts = combined.loc[combined["station_has_internal_conflict"]]
    cross_conflicts = combined.loc[combined["cross_source_value_set_conflict"]]
    summary = {
        "status": "OPENAQ_V9_STATION_TIME_CONFLICT_AUDIT_COMPLETE",
        "bronze_pm25_variable_rows": len(bronze),
        "bronze_station_time_grains": len(bronze_agg),
        "bronze_station_time_internal_value_or_unit_conflict_groups": len(
            bronze_conflicts
        ),
        "bronze_rows_in_internal_conflict_groups": int(
            bronze_conflicts["bronze_rows"].sum()
        ),
        "historical_station_pm25_rows": len(station),
        "historical_station_time_grains": len(station_agg),
        "historical_station_internal_value_or_unit_conflict_groups": len(
            station_conflicts
        ),
        "historical_station_rows_in_conflict_groups": int(
            station_conflicts["station_rows"].sum()
        ),
        "cross_panel_station_time_common_grains": int(
            ((combined["bronze_rows"] > 0) & (combined["station_rows"] > 0)).sum()
        ),
        "cross_panel_value_set_match_groups": int(
            combined["cross_source_value_set_match"].sum()
        ),
        "cross_panel_value_set_conflict_groups": len(cross_conflicts),
        "source_panel_mutated": False,
        "deduplication_applied": False,
        "conflict_resolution_applied": False,
    }
    SUMMARY_PATH.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# OpenAQ v9 PM2.5 Station-Time Conflict Audit — 2026-12-10",
        "",
        "## Method",
        "",
        "- Groups rows by sensor ID and UTC event time, without including observed value in the grouping key.",
        "- Detects whether multiple distinct numeric values or units exist for the same sensor/time within Bronze and within the historical station panel.",
        "- Compares value sets between Bronze and station panel for common sensor/time grains.",
        "- Read-only; no deduplication, conflict selection, or source mutation is performed.",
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
        "## Highest-priority conflict groups",
        "",
        "| Sensor | Event time (UTC) | Bronze rows | Bronze values | Historical rows | Historical values | Cross-panel conflict |",
        "|---|---|---:|---|---:|---|---|",
    ]
    priority = combined.loc[
        combined["bronze_has_internal_conflict"]
        | combined["station_has_internal_conflict"]
        | combined["cross_source_value_set_conflict"]
    ].copy()
    priority = priority.sort_values(
        [
            "cross_source_value_set_conflict",
            "station_has_internal_conflict",
            "bronze_has_internal_conflict",
        ],
        ascending=False,
    ).head(40)
    for row in priority.to_dict(orient="records"):
        lines.append(
            f"| {row['station_id_norm']} | {row['event_time_norm']} "
            f"| {row['bronze_rows']} | {row['bronze_distinct_values']} "
            f"| {row['station_rows']} | {row['station_distinct_values']} "
            f"| {row['cross_source_value_set_conflict']} |"
        )
    lines += [
        "",
        "## Decision",
        "",
        "**Do not select one of conflicting station-time values automatically. Preserve original records, quarantine ambiguous grains from supervised evaluation, and resolve against provider/sensor QA evidence before any label use.**",
        "",
        f"Detailed CSV: {CSV_PATH.relative_to(ROOT).as_posix()}.",
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": summary["status"],
                "summary": summary,
                "csv": str(CSV_PATH),
                "report": str(REPORT_PATH),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
