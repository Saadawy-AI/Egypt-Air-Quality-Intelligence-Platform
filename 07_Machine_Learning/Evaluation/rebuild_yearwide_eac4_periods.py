from __future__ import annotations
import json
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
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
TZ = ZoneInfo("Africa/Cairo")
YEAR = 2025
PERIODS = {
    "morning": (time(6), time(12)),
    "midday": (time(12), time(18)),
    "evening_night": (time(18), time(6)),
}


def expected_times(day, start_t, end_t, night=False):
    start = datetime.combine(day, start_t, tzinfo=TZ)
    end_day = day + timedelta(days=1) if night else day
    end = datetime.combine(end_day, end_t, tzinfo=TZ)
    s = pd.Timestamp(start).tz_convert("UTC")
    e = pd.Timestamp(end).tz_convert("UTC")
    first = s.ceil("3h")
    return (
        pd.date_range(first, e, freq="3h", inclusive="left")
        if first < e
        else pd.DatetimeIndex([], tz="UTC")
    )


def audit(pollutant):
    base = (
        ROOT
        / "data"
        / "staging"
        / "research"
        / f"cams_eac4_{'full_year_2025' if pollutant == 'pm25' else 'pm10_full_year_2025'}"
    )
    source = base / f"governorate_{pollutant}_3hourly_all_months.csv"
    if not source.exists():
        raise FileNotFoundError(source)
    df = pd.read_csv(source)
    df["valid_time"] = pd.to_datetime(df["valid_time"], utc=True)
    value = f"{pollutant}_ug_m3"
    required = {"governorate_code", "governorate_name", "valid_time", value}
    if not required.issubset(df.columns):
        raise ValueError(f"Missing columns: {required - set(df.columns)}")
    if df.duplicated(["governorate_code", "valid_time"]).any():
        raise ValueError("Duplicate governorate/time keys")
    if df[value].isna().any():
        raise ValueError("Null concentration values in hourly input")
    df["local_date"] = df["valid_time"].dt.tz_convert(TZ).dt.date
    govs = sorted(df.governorate_code.unique())
    if len(govs) != 27:
        raise ValueError(f"Expected 27 governorates, found {len(govs)}")
    lookup = {}
    for gov, g in df.groupby("governorate_code"):
        lookup[gov] = g.set_index("valid_time")[value].sort_index()
    rows = []
    for day in pd.date_range(f"{YEAR}-01-01", f"{YEAR}-12-31", freq="D").date:
        for period, (st, et) in PERIODS.items():
            expected = expected_times(day, st, et, period == "evening_night")
            if not len(expected):
                raise ValueError(f"No expected native timestamps for {day} {period}")
            for gov in govs:
                s = lookup[gov]
                vals = s.reindex(expected)
                observed = int(vals.notna().sum())
                complete = observed == len(expected)
                rows.append(
                    {
                        "year": YEAR,
                        "governorate_code": int(gov),
                        "governorate_name": str(
                            df.loc[df.governorate_code == gov, "governorate_name"].iloc[
                                0
                            ]
                        ),
                        "period_start_date": day.isoformat(),
                        "period": period,
                        "expected_samples": int(len(expected)),
                        "sample_count": observed,
                        "missing_samples": int(len(expected) - observed),
                        f"{pollutant}_mean_ug_m3": float(vals.mean())
                        if complete
                        else np.nan,
                        "is_complete": bool(complete),
                        "missing_utc_timestamps": ";".join(
                            str(x) for x in expected[vals.isna()]
                        )
                        if not complete
                        else "",
                    }
                )
    out = pd.DataFrame(rows)
    outpath = base / f"governorate_{pollutant}_3period_yearwide.csv"
    out.to_csv(outpath, index=False)
    complete = out[out.is_complete]
    incomplete = out[~out.is_complete]
    summary = {
        "status": "RESEARCH_ONLY_YEARWIDE_REAGGREGATION",
        "pollutant": pollutant,
        "year": YEAR,
        "timezone": "Africa/Cairo",
        "source_cadence": "3-hourly UTC",
        "source_hourly_file": source.name,
        "period_definitions": {
            "morning": "06:00-12:00",
            "midday": "12:00-18:00",
            "evening_night": "18:00-06:00 next local day",
        },
        "night_attribution": "00:00-06:00 local samples belong to previous local date",
        "expected_samples_dst_aware": {
            k: sorted({int(x) for x in v})
            for k, v in out.groupby("period").expected_samples
        },
        "governorates": len(govs),
        "period_groups": len(out),
        "complete_groups": len(complete),
        "incomplete_groups": len(incomplete),
        "complete_by_period": {
            str(k): int(v) for k, v in complete.groupby("period").size().items()
        },
        "incomplete_by_period": {
            str(k): int(v) for k, v in incomplete.groupby("period").size().items()
        },
        "incomplete_dates": incomplete.groupby(["period_start_date", "period"])
        .size()
        .reset_index(name="governorate_groups")
        .to_dict("records"),
        "outputs": [outpath.name],
        "limitations": [
            "CAMS EAC4 is modeled reanalysis, not ground-monitor observations or operational forecasts.",
            "Strict completeness requires every expected native 3-hourly sample.",
            "No training, Gold publication, or production writes.",
        ],
    }
    (base / f"yearwide_{pollutant}_period_audit.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(
        "YEARWIDE_AUDIT",
        pollutant,
        "complete",
        len(complete),
        "incomplete",
        len(incomplete),
        "by_period",
        summary["incomplete_by_period"],
        "output",
        outpath,
        flush=True,
    )
    if len(incomplete):
        print(
            "INCOMPLETE_DETAILS",
            incomplete.groupby(
                ["period_start_date", "period", "expected_samples", "sample_count"]
            )
            .size()
            .to_dict(),
            flush=True,
        )


def main():
    audit("pm25")
    audit("pm10")


if __name__ == "__main__":
    main()
