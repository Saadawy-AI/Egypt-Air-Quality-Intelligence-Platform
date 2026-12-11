from __future__ import annotations

import json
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
STAGING = ROOT / "data" / "staging" / "research"
ANALYTICS = ROOT / "data" / "analytics"
SOURCES = [
    {
        "year": 2024,
        "directory": STAGING / "cams_eac4_full_year_2024",
        "csv": "governorate_pm25_3hourly_all_months_leap_corrected.csv",
        "audit": "yearwide_pm25_period_audit_leap_corrected.json",
        "leap_corrected": True,
    },
    {
        "year": 2025,
        "directory": STAGING / "cams_eac4_full_year_2025",
        "csv": "governorate_pm25_3hourly_all_months.csv",
        "audit": "yearwide_pm25_period_audit.json",
        "leap_corrected": False,
    },
]
OUTPUT_CSV = ANALYTICS / "cams_eac4_map_research_2024_2025.csv"
OUTPUT_MANIFEST = ANALYTICS / "cams_eac4_map_research_2024_2025_manifest.json"


def load_year(source: dict) -> tuple[pd.DataFrame, dict]:
    directory = source["directory"]
    source_manifest = json.loads(
        (directory / "manifest.json").read_text(encoding="utf-8")
    )
    audit = json.loads((directory / source["audit"]).read_text(encoding="utf-8"))
    if "RESEARCH_STAGING_ONLY" not in source_manifest.get("status", ""):
        raise ValueError(
            f"{source['year']}: source manifest is not explicitly research staging."
        )
    if audit.get("year", source["year"]) != source["year"]:
        raise ValueError(f"{source['year']}: yearwide audit year mismatch.")
    if audit.get("pollutant") != "pm25":
        raise ValueError(f"{source['year']}: expected PM2.5 yearwide audit.")

    path = directory / source["csv"]
    frame = pd.read_csv(path, dtype={"governorate_code": "string"})
    required = {
        "valid_time",
        "governorate_code",
        "governorate_name",
        "spatial_coverage_ratio",
        "matched_grid_cells",
        "pm25_ug_m3",
        "source_month",
        "local_time",
        "local_date",
        "local_hour",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"{source['year']}: missing source columns: {missing}")

    frame["governorate_code"] = frame["governorate_code"].str.strip().str.zfill(2)
    frame["local_date"] = pd.to_datetime(
        frame["local_date"], errors="coerce"
    ).dt.strftime("%Y-%m-%d")
    frame["local_hour"] = pd.to_numeric(frame["local_hour"], errors="coerce")
    frame["pm25_ug_m3"] = pd.to_numeric(frame["pm25_ug_m3"], errors="coerce")
    frame["spatial_coverage_ratio"] = pd.to_numeric(
        frame["spatial_coverage_ratio"], errors="coerce"
    )
    frame["matched_grid_cells"] = pd.to_numeric(
        frame["matched_grid_cells"], errors="coerce"
    )
    frame["year"] = source["year"]

    expected_days = 366 if source["year"] % 4 == 0 else 365
    dates = sorted(frame["local_date"].dropna().unique().tolist())
    expected_dates = (
        pd.date_range(f"{source['year']}-01-01", f"{source['year']}-12-31", freq="D")
        .strftime("%Y-%m-%d")
        .tolist()
    )
    if dates != expected_dates:
        raise ValueError(
            f"{source['year']}: date coverage is not a continuous full calendar year."
        )
    if len(frame) != expected_days * 8 * 27:
        raise ValueError(f"{source['year']}: unexpected row count {len(frame)}.")
    if frame.duplicated(["valid_time", "governorate_code"]).any():
        raise ValueError(f"{source['year']}: duplicate timestamp/governorate rows.")
    if frame["governorate_code"].nunique() != 27:
        raise ValueError(f"{source['year']}: expected 27 governorates.")
    counts_per_date = frame.groupby("local_date").agg(
        rows=("governorate_code", "size"),
        governorates=("governorate_code", "nunique"),
        timestamps=("valid_time", "nunique"),
    )
    if not (
        counts_per_date["governorates"].eq(27)
        & counts_per_date["rows"].eq(counts_per_date["timestamps"] * 27)
        & counts_per_date["timestamps"].between(7, 9)
    ).all():
        raise ValueError(
            f"{source['year']}: local-date groups have missing governorates or unexpected DST-aware timestamp counts."
        )
    expected_native_timestamps = expected_days * 8
    if frame["valid_time"].nunique() != expected_native_timestamps:
        raise ValueError(
            f"{source['year']}: unexpected native 3-hourly timestamp count."
        )
    if frame["pm25_ug_m3"].isna().any() or frame["pm25_ug_m3"].lt(0).any():
        raise ValueError(f"{source['year']}: PM2.5 contains null or negative values.")
    if frame["local_hour"].isna().any() or not frame["local_hour"].between(0, 23).all():
        raise ValueError(f"{source['year']}: invalid local-hour values.")

    frame["valid_time_utc"] = pd.to_datetime(frame["valid_time"], utc=True).dt.strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    frame["valid_time_cairo"] = frame["local_time"].astype(str)
    frame["local_period_code"] = pd.cut(
        frame["local_hour"],
        bins=[-1, 7, 15, 23],
        labels=["P00_08", "P08_16", "P16_24"],
    ).astype("string")
    labels = {"P00_08": "00:00-08:00", "P08_16": "08:00-16:00", "P16_24": "16:00-24:00"}
    frame["local_period_label"] = frame["local_period_code"].map(labels)
    frame["spatial_coverage_percent"] = frame["spatial_coverage_ratio"] * 100.0
    frame["source_year"] = source["year"]

    output_columns = [
        "valid_time_utc",
        "valid_time_cairo",
        "local_date",
        "local_hour",
        "local_period_code",
        "local_period_label",
        "governorate_code",
        "governorate_name",
        "pm25_ug_m3",
        "spatial_coverage_percent",
        "matched_grid_cells",
        "source_month",
        "source_year",
    ]
    summary = {
        "year": source["year"],
        "source_csv": str(path.relative_to(ROOT)),
        "source_manifest_status": source_manifest.get("status"),
        "yearwide_audit_status": audit.get("status"),
        "leap_day_corrected": source["leap_corrected"],
        "rows": int(len(frame)),
        "days": int(len(dates)),
        "months": sorted(frame["source_month"].dropna().astype(str).unique().tolist()),
        "governorates": int(frame["governorate_code"].nunique()),
        "native_timestamps": int(frame["valid_time_utc"].nunique()),
        "manifest_declared_native_timestamps": source_manifest.get(
            "total_native_timestamps"
        ),
        "period_audit_incomplete_groups": int(audit.get("incomplete_groups", 0)),
        "period_audit_incomplete_dates": audit.get("incomplete_dates", []),
    }
    return frame[output_columns].copy(), summary


def main() -> None:
    ANALYTICS.mkdir(parents=True, exist_ok=True)
    frames = []
    summaries = []
    for source in SOURCES:
        frame, summary = load_year(source)
        frames.append(frame)
        summaries.append(summary)

    combined = pd.concat(frames, ignore_index=True)
    combined = combined.sort_values(
        ["local_date", "valid_time_utc", "governorate_code"], kind="stable"
    )
    if combined.duplicated(["valid_time_utc", "governorate_code"]).any():
        raise ValueError(
            "Combined PM2.5 map data contains duplicate timestamp/governorate keys."
        )

    combined.to_csv(OUTPUT_CSV, index=False, encoding="utf-8")
    manifest = {
        "status": "RESEARCH_ONLY_NOT_VALIDATED_GOLD_NOT_PRODUCTION",
        "dataset": "CAMS EAC4 PM2.5 Egypt governorate 3-hourly research map extension",
        "provider": "Copernicus Atmosphere Data Store",
        "years": [2024, 2025],
        "timezone": "Africa/Cairo",
        "source_cadence": "3-hourly UTC",
        "spatial_resolution_degrees": 0.75,
        "row_count": int(len(combined)),
        "date_start": str(combined["local_date"].min()),
        "date_end": str(combined["local_date"].max()),
        "unique_dates": int(combined["local_date"].nunique()),
        "governorates": int(combined["governorate_code"].nunique()),
        "months_available": sorted(
            {date[:7] for date in combined["local_date"].dropna().astype(str)}
        ),
        "source_summaries": summaries,
        "limitations": [
            "This map extension is built from research-staged yearly reaggregations, not the independently validated Delta Gold snapshot.",
            "The lower Governorate Deep Dive, Monthly Gold and EDA sections continue to use the validated January 2024 snapshot only.",
            "CAMS EAC4 is modeled atmospheric reanalysis, not ground-station observations or an operational forecast.",
            "The source yearwide period audits report 27 incomplete evening/night period groups at each year-end; the 3-hourly native map rows pass the date/governorate coverage checks in this builder.",
            "The 2024 source manifest declares 2920 native timestamps while its leap-corrected yearwide governorate CSV contains 2928 unique UTC timestamps; this source metadata discrepancy is surfaced in source_summaries and needs reconciliation before Gold promotion.",
            "No Gold publication, production model training, cloud write or operational pipeline change is performed by this script.",
        ],
    }
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "csv": str(OUTPUT_CSV),
                "manifest": str(OUTPUT_MANIFEST),
                "row_count": len(combined),
                "date_start": manifest["date_start"],
                "date_end": manifest["date_end"],
                "unique_dates": manifest["unique_dates"],
                "governorates": manifest["governorates"],
                "months_available": manifest["months_available"],
                "source_summaries": summaries,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
