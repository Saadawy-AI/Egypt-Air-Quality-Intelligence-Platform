"""Build a local-only PM2.5 research input from archived OpenAQ JSONL.

This script never writes to Bronze/Silver/Gold or production tables. It excludes
unknown geography and identity conflicts, performs no interpolation, and writes
a new isolated Parquet research dataset for horizon qualification only.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pandas as pd


def build_research_frame(input_jsonl: Path) -> tuple[pd.DataFrame, dict]:
    rows = []
    rejected = {
        "non_openaq_or_non_pm25": 0,
        "invalid_timestamp_or_value": 0,
        "missing_location_or_sensor_identity": 0,
        "unknown_governorate": 0,
    }
    with input_jsonl.open("r", encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            data = record.get("data") or {}
            metadata = record.get("metadata") or {}
            if record.get("source") != "openaq" or str(
                data.get("pollutant", "")
            ).lower() not in {"pm25", "pm2.5"}:
                rejected["non_openaq_or_non_pm25"] += 1
                continue
            try:
                event_time = pd.to_datetime(
                    record.get("timestamp"), utc=True, errors="raise"
                )
                value = float(data.get("value"))
                if not math.isfinite(value) or value < 0:
                    raise ValueError("invalid concentration")
            except (TypeError, ValueError, OverflowError):
                rejected["invalid_timestamp_or_value"] += 1
                continue
            governorate = record.get("governorate")
            if not isinstance(governorate, str) or not governorate.strip():
                rejected["unknown_governorate"] += 1
                continue
            if not metadata.get("location_id") or not metadata.get("sensor_id"):
                rejected["missing_location_or_sensor_identity"] += 1
                continue
            rows.append(
                {
                    "source": "openaq",
                    "metric": "PM25",
                    "window_start": event_time.floor("h"),
                    "governorate": governorate.strip(),
                    "value": value,
                    "unit": str(data.get("unit") or "").strip(),
                    "location_id": str(metadata.get("location_id") or ""),
                    "sensor_id": str(metadata.get("sensor_id") or ""),
                    "interval": str(metadata.get("interval") or ""),
                    "period_end": str(metadata.get("datetime_to") or ""),
                }
            )

    raw = pd.DataFrame(rows)
    if raw.empty:
        raise RuntimeError(
            "No usable OpenAQ PM2.5 rows with source governorate labels."
        )

    identity = ["location_id", "sensor_id", "metric", "window_start"]
    conflict_counts = raw.groupby(identity, dropna=False).agg(
        value_variants=("value", "nunique"),
        unit_variants=("unit", "nunique"),
        interval_variants=("interval", "nunique"),
        period_end_variants=("period_end", "nunique"),
    )
    conflict_index = conflict_counts[
        (conflict_counts["value_variants"] > 1)
        | (conflict_counts["unit_variants"] > 1)
        | (conflict_counts["interval_variants"] > 1)
        | (conflict_counts["period_end_variants"] > 1)
    ].index
    if len(conflict_index):
        conflict_keys = pd.MultiIndex.from_frame(raw[identity])
        conflict_mask = conflict_keys.isin(conflict_index)
        conflict_rows = int(conflict_mask.sum())
        raw = raw.loc[~conflict_mask].copy()
    else:
        conflict_rows = 0

    before_exact_dedupe = len(raw)
    raw = raw.drop_duplicates(
        subset=identity + ["value", "unit", "interval", "period_end"]
    )
    exact_duplicates = before_exact_dedupe - len(raw)

    hourly = (
        raw.groupby(["source", "metric", "governorate", "window_start"], as_index=False)
        .agg(average_value=("value", "mean"), measurement_count=("value", "count"))
        .sort_values(["governorate", "window_start"])
        .reset_index(drop=True)
    )
    if hourly.empty:
        raise RuntimeError("No conflict-free hourly PM2.5 observations remain.")

    summary = {
        "input_jsonl": str(input_jsonl),
        "candidate_source_rows": int(len(rows)),
        "hourly_research_rows": int(len(hourly)),
        "conflicting_identity_rows_excluded": conflict_rows,
        "exact_duplicate_rows_removed": exact_duplicates,
        "rejected": rejected,
        "time_start_utc": hourly["window_start"].min().isoformat(),
        "time_end_utc": hourly["window_start"].max().isoformat(),
        "governorates": sorted(hourly["governorate"].unique().tolist()),
        "rows_by_governorate": {
            str(name): int(count)
            for name, count in hourly.groupby("governorate").size().items()
        },
        "policy": {
            "scope": "local research only; not a production Gold dataset",
            "unknown_source_governorates": "excluded; no polygon assignment inferred",
            "conflicting_source_identity": "all variants excluded",
            "duplicate_policy": "exact source identity/value/unit replays collapsed",
            "missing_hours": "not interpolated; evaluator aligns exact UTC targets",
            "timestamp_semantics": "source timestamp preserved as current event-time candidate; DWH period semantics remain pending Gate 0",
        },
    }
    return hourly, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-jsonl",
        default="data/staging/openaq_pm25_historical.jsonl",
    )
    parser.add_argument(
        "--output-root",
        default="data/staging/research/pm25_horizon_input_20261208",
    )
    args = parser.parse_args()

    source = Path(args.input_jsonl)
    output = Path(args.output_root)
    if output.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing research output: {output}"
        )
    frame, summary = build_research_frame(source)
    output.mkdir(parents=True, exist_ok=False)
    frame.to_parquet(output / "pm25_hourly.parquet", index=False, compression="snappy")
    (output / "source_profile.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"RESEARCH_PARQUET_ROOT={output}")


if __name__ == "__main__":
    main()
