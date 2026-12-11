"""Add per-sensor observed timestamp-gap diagnostics to the v2 report."""

from pathlib import Path

import pandas as pd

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
OUTPUT = ROOT / "data/processed/ml_multisource_v9/openaq_sensor_readiness_v2"
REPORT = ROOT / "docs/reports/OPENAQ_SENSOR_READINESS_LEDGER_V2_2026-12-10.md"


def main() -> None:
    ledger = pd.read_csv(OUTPUT / "sensor_readiness_ledger.csv")
    pm = ledger.loc[ledger["parameter_name"].astype(str).str.lower().eq("pm25")].copy()
    pm = pm.sort_values("sensor_id")
    lines = [
        "## Historical PM2.5 timestamp-spacing diagnostics",
        "",
        "| Sensor | Unique timestamps | Median gap (h) | P95 gap (h) | Maximum gap (h) | Gaps over 24h | Conflicting station-times |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in pm.to_dict(orient="records"):

        def value(name):
            item = row.get(name)
            return "—" if pd.isna(item) else str(item)

        lines.append(
            f"| {row['sensor_id']} | {int(row['historical_unique_event_timestamps'])} "
            f"| {value('historical_median_observed_gap_hours')} "
            f"| {value('historical_p95_observed_gap_hours')} "
            f"| {value('historical_max_observed_gap_hours')} "
            f"| {int(row['historical_gaps_over_24h'])} "
            f"| {int(row['historical_station_time_conflict_groups'])} |"
        )
    lines += [
        "",
        "These statistics are calculated from distinct historical PM2.5 event timestamps. They are descriptive time-spacing diagnostics only; they do not prove an instrument's configured averaging period, completeness, calibration, or fitness for ground-truth labeling.",
        "",
    ]
    report = REPORT.read_text(encoding="utf-8")
    anchor = "## Decision controls"
    if report.count(anchor) != 1:
        raise RuntimeError("Expected one decision-controls anchor in the v2 report.")
    report = report.replace(anchor, "\n".join(lines) + anchor, 1)
    REPORT.write_text(report, encoding="utf-8")
    print(
        {
            "report": str(REPORT),
            "pm25_sensor_rows": len(pm),
            "sensor_timing": pm[
                [
                    "sensor_id",
                    "historical_unique_event_timestamps",
                    "historical_median_observed_gap_hours",
                    "historical_max_observed_gap_hours",
                    "historical_gaps_over_24h",
                    "historical_station_time_conflict_groups",
                ]
            ].to_dict(orient="records"),
        }
    )


if __name__ == "__main__":
    main()
