"""Read-only pilot: aggregate the verified CAMS EAC4 sample into EAQI's 3 daily periods.

This is a source qualification utility. It does not train a model or publish Gold data.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


import sys

ROOT = Path(__file__).resolve().parents[2]

for _eaqi_layer_path in (
    ROOT / "02_Data_Ingestion" / "Collectors",
    ROOT / "02_Data_Ingestion" / "Source_Adapters",
    ROOT / "03_Data_Transport",
    ROOT / "04_Big_Data_Processing" / "Shared_Components",
    ROOT / "07_Machine_Learning",
):
    if str(_eaqi_layer_path) not in sys.path:
        sys.path.insert(0, str(_eaqi_layer_path))
DEFAULT_INPUT = (
    ROOT / "data" / "analytics" / "cams_eac4_analysis" / "prepared_hourly.csv"
)
REPORT_DIR = ROOT / "docs" / "reports"
EXPECTED_SAMPLES = {"MORNING": 2, "MIDDAY": 2, "EVENING_NIGHT": 4}


def build_period_frame(source: pd.DataFrame) -> pd.DataFrame:
    required = {
        "valid_time_cairo",
        "local_date",
        "local_hour",
        "governorate_code",
        "governorate_name",
        "pm25_ug_m3",
        "spatial_coverage_percent",
        "effective_grid_cells",
    }
    missing = sorted(required - set(source.columns))
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    frame = source.copy()
    frame["valid_time_cairo"] = pd.to_datetime(
        frame["valid_time_cairo"], errors="raise"
    )
    frame["local_date"] = pd.to_datetime(frame["local_date"], errors="raise").dt.date
    frame["local_hour"] = pd.to_numeric(frame["local_hour"], errors="raise").astype(int)
    frame["pm25_ug_m3"] = pd.to_numeric(frame["pm25_ug_m3"], errors="coerce")
    frame["spatial_coverage_percent"] = pd.to_numeric(
        frame["spatial_coverage_percent"], errors="coerce"
    )
    frame["effective_grid_cells"] = pd.to_numeric(
        frame["effective_grid_cells"], errors="coerce"
    )

    def period(hour: int) -> str:
        if 6 <= hour < 12:
            return "MORNING"
        if 12 <= hour < 18:
            return "MIDDAY"
        return "EVENING_NIGHT"

    frame["period_code"] = frame["local_hour"].map(period)
    # Night is attributed to the local date on which the period starts.
    frame["period_local_date"] = frame["local_date"]
    night_after_midnight = frame["period_code"].eq("EVENING_NIGHT") & frame[
        "local_hour"
    ].lt(6)
    frame.loc[night_after_midnight, "period_local_date"] = (
        pd.to_datetime(frame.loc[night_after_midnight, "local_date"])
        - np.timedelta64(1, "D")
    ).dt.date

    keys = ["period_local_date", "period_code", "governorate_code", "governorate_name"]
    grouped = (
        frame.groupby(keys, dropna=False)
        .agg(
            valid_samples=("pm25_ug_m3", "count"),
            mean_pm25_ug_m3=("pm25_ug_m3", "mean"),
            max_pm25_ug_m3=("pm25_ug_m3", "max"),
            min_spatial_coverage_pct=("spatial_coverage_percent", "min"),
            min_effective_grid_cells=("effective_grid_cells", "min"),
            duplicate_timestamps=(
                "valid_time_cairo",
                lambda x: int(x.duplicated().sum()),
            ),
        )
        .reset_index()
    )
    grouped["expected_samples"] = grouped["period_code"].map(EXPECTED_SAMPLES)
    grouped["sample_coverage_ratio"] = (
        grouped["valid_samples"] / grouped["expected_samples"]
    ).clip(upper=1.0)
    grouped["strict_complete"] = (
        grouped["valid_samples"].eq(grouped["expected_samples"])
        & grouped["duplicate_timestamps"].eq(0)
        & grouped["mean_pm25_ug_m3"].notna()
    )
    return grouped


def main() -> None:
    source = pd.read_csv(DEFAULT_INPUT)
    periods = build_period_frame(source)
    governorates = int(source["governorate_code"].nunique())
    start = str(source["local_date"].min())
    end = str(source["local_date"].max())
    total_expected = len(periods)
    complete = int(periods["strict_complete"].sum())
    incomplete = periods.loc[~periods["strict_complete"]].copy()

    summary = {
        "pilot": "cams_eac4_january_2024_three_period_aggregation",
        "source_file": str(DEFAULT_INPUT.relative_to(ROOT)),
        "source_classification": "REANALYSIS_NOT_GROUND_TRUTH",
        "source_native_cadence_hours": 3,
        "timezone": "Africa/Cairo",
        "source_rows": int(len(source)),
        "governorates": governorates,
        "local_date_start": start,
        "local_date_end": end,
        "period_slots_profiled": total_expected,
        "strict_complete_slots": complete,
        "strict_complete_pct": round(100 * complete / total_expected, 3),
        "incomplete_slots": int(len(incomplete)),
        "incomplete_by_period": {
            str(k): int(v) for k, v in incomplete.groupby("period_code").size().items()
        },
        "period_definitions": {
            "MORNING": {
                "local_start": "06:00",
                "local_end": "12:00",
                "expected_samples": 2,
            },
            "MIDDAY": {
                "local_start": "12:00",
                "local_end": "18:00",
                "expected_samples": 2,
            },
            "EVENING_NIGHT": {
                "local_start": "18:00",
                "local_end": "06:00+1d",
                "expected_samples": 4,
                "date_attribution": "period_start_local_date",
            },
        },
        "aggregation": "arithmetic mean of native 3-hourly PM2.5 values in each local period",
        "strict_training_label_rule": "all expected native samples present; no duplicate timestamps; PM2.5 non-null",
        "spatial_quality": {
            "min_spatial_coverage_pct": float(source["spatial_coverage_percent"].min()),
            "min_effective_grid_cells": float(source["effective_grid_cells"].min()),
        },
        "pm25_null_rows": int(source["pm25_ug_m3"].isna().sum()),
        "duplicate_source_keys": int(
            source.duplicated(["valid_time_utc", "governorate_code"]).sum()
        ),
        "pm10_available": "not present in this EAC4 pilot export",
        "model_training_performed": False,
        "gold_published": False,
        "qualification": "PERIOD_AGGREGATION_PILOT_ONLY_NOT_TRAINING_READY",
    }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = REPORT_DIR / "ML_EAC4_3PERIOD_AGGREGATION_PILOT_2026-12-09.json"
    md_path = REPORT_DIR / "ML_EAC4_3PERIOD_AGGREGATION_PILOT_2026-12-09.md"
    json_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    lines = [
        "# EAQI CAMS EAC4 — Three-Period Aggregation Pilot",
        "",
        "**Status:** Read-only source qualification. No training or Gold publication.",
        "",
        f"- Source: `{summary['source_file']}`",
        f"- Classification: **{summary['source_classification']}**",
        f"- Native cadence: {summary['source_native_cadence_hours']} hours",
        f"- Local dates: {start} through {end}",
        f"- Governorates: {governorates}/27",
        f"- Source rows: {len(source):,}",
        f"- Profiled governorate-period slots: {total_expected:,}",
        f"- Strictly complete slots: {complete:,} ({summary['strict_complete_pct']}%)",
        f"- Incomplete slots: {len(incomplete):,}",
        "",
        "## Period rules",
        "",
        "| Period | Local interval | Expected 3-hour samples |",
        "|---|---|---:|",
        "| Morning | 06:00–12:00 | 2 |",
        "| Midday | 12:00–18:00 | 2 |",
        "| Evening/Night | 18:00–06:00 next day | 4 |",
        "",
        "Night samples from 00:00–06:00 are attributed to the previous local date,",
        "the date on which the night period began.",
        "",
        "## Strict completeness",
        "",
        "A period is complete only when every expected native sample is present,",
        "there are no duplicate timestamps, and PM2.5 is non-null. No interpolation",
        "or forward filling is used.",
        "",
        f"- Incomplete slots by period: `{json.dumps(summary['incomplete_by_period'], ensure_ascii=False)}`",
        f"- Minimum spatial coverage: {summary['spatial_quality']['min_spatial_coverage_pct']:.3f}%",
        f"- Minimum effective grid cells: {summary['spatial_quality']['min_effective_grid_cells']:.3f}",
        f"- PM2.5 null rows: {summary['pm25_null_rows']}",
        f"- Duplicate source keys: {summary['duplicate_source_keys']}",
        "- PM10: not present in this pilot export; remains a separate source blocker.",
        "",
        "## Interpretation and limits",
        "",
        "This verifies only that the existing January 2024 EAC4 sample can be mapped",
        "to the approved three-period product windows. It does not establish multi-season",
        "training depth, operational forecast skill, station-level accuracy, PM10",
        "availability, or seven-day forecast capability. EAC4 remains modeled reanalysis,",
        "not ground-monitor truth and not an operational forecast.",
        "",
        "**Decision:** use these period rules as a candidate aggregation contract for",
        "the EAC4 source cohort, subject to extension across multiple years and a",
        "separate independent observational validation study.",
        "",
    ]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": summary["qualification"],
                "governorates": governorates,
                "period_slots": total_expected,
                "strict_complete_slots": complete,
                "strict_complete_pct": summary["strict_complete_pct"],
                "incomplete_by_period": summary["incomplete_by_period"],
                "json_report": str(json_path),
                "markdown_report": str(md_path),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
