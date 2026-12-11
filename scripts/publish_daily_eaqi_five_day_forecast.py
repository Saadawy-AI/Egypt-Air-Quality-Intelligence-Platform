from __future__ import annotations
import csv
import json
import os
import shutil
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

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
STREAMLIT_APP_ROOT = ROOT / "09_Consumption" / "Streamlit"
if str(STREAMLIT_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(STREAMLIT_APP_ROOT))
from scripts.run_current_eaqi_five_day_research_forecast import run_forecast  # noqa: E402
from research_daily_forecast import (  # noqa: E402
    load_daily_research_forecast,
    load_period_research_forecast,
    sha256_file,
)

CAIRO = ZoneInfo("Africa/Cairo")
OUTPUT_ROOT = ROOT / "data/processed/current_research_forecasts"
PUBLISHED_DIR = OUTPUT_ROOT / "current"
# This is the read-only bind mount consumed by the main Streamlit dashboard.
DASHBOARD_PUBLISHED_DIR = ROOT / "06_Lakehouse_Storage/Forecasts_Data/current"
LOG_DIR = ROOT / "logs/eaqi_daily_forecast"
CSV_NAME = "current_eaqi_daily_pm25_pm10_aqi_5day_all_governorates.csv"
XLSX_NAME = "current_eaqi_daily_pm25_pm10_aqi_5day_all_governorates.xlsx"
PERIOD_CSV_NAME = "current_eaqi_period_pm25_pm10_5day_predictions.csv"
PERIOD_SHA_NAME = PERIOD_CSV_NAME + ".sha256"
DASHBOARD_ARTIFACTS = (
    CSV_NAME,
    XLSX_NAME,
    PERIOD_CSV_NAME,
    PERIOD_SHA_NAME,
    "run_manifest.json",
    "run_manifest.sha256",
)


def log(message):
    line = f"[{datetime.now(CAIRO).isoformat(timespec='seconds')}] {message}"
    print(line, flush=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with (LOG_DIR / "daily_publish.log").open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def build_daily_table(run_dir):
    import pandas as pd

    features = pd.read_csv(
        run_dir / "current_noaa_gfs_model_features.csv", dtype={"governorate_code": str}
    )
    daily = pd.read_csv(
        run_dir / "daily_aqi_research_24h.csv", dtype={"governorate_code": str}
    )
    names = features[["governorate_code", "governorate_name"]].drop_duplicates()
    if names["governorate_code"].nunique() != 26:
        raise ValueError("Expected 26 governorates.")
    merged = daily.merge(
        names, on="governorate_code", how="left", validate="many_to_one"
    )
    if len(merged) != 130 or merged["governorate_name"].isna().any():
        raise ValueError("Expected 130 named daily rows.")
    rows = []
    for r in merged.to_dict(orient="records"):
        rows.append(
            {
                "governorate_code": str(r["governorate_code"]).zfill(2),
                "governorate_name": str(r["governorate_name"]),
                "forecast_date": str(r["forecast_date"]),
                "PM25_daily_mean_24h_ug_m3": round(
                    float(r["pm25_daily_mean_24h_ug_m3"]), 2
                ),
                "PM10_daily_mean_24h_ug_m3": round(
                    float(r["pm10_daily_mean_24h_ug_m3"]), 2
                ),
                "AQI_24h": int(r["aqi"]),
                "AQI_category": str(r["aqi_category"]),
                "dominant_pollutant": str(r["dominant_pollutant"]),
                "AQI_method": str(r["aqi_standard"]),
            }
        )
    return sorted(rows, key=lambda row: (row["governorate_name"], row["forecast_date"]))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_xlsx(path, rows, manifest):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Daily Forecast"
    headers = list(rows[0])
    ws.append(headers)
    for row in rows:
        ws.append([row[k] for k in headers])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="17365D")
        cell.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
    for i, width in enumerate([16, 22, 16, 24, 24, 12, 32, 22, 35], 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    readme = wb.create_sheet("Read Me")
    readme.append(["Field", "Interpretation"])
    readme.append(
        [
            "Coverage",
            "{} through {}; 26 governorates; Damietta excluded.".format(
                manifest["target_date_start_cairo"], manifest["target_date_end_cairo"]
            ),
        ]
    )
    readme.append(
        ["PM values", "Daily 24-hour mean, weighted from 6h, 6h and 12h model periods."]
    )
    readme.append(
        ["AQI", "US EPA 2024 PM 24-hour breakpoints; not an official Egyptian AQI."]
    )
    readme.append(
        [
            "Target semantics",
            "CAMS EAC4 modeled-reanalysis emulation; not ground-station observations.",
        ]
    )
    readme.append(
        [
            "Operational status",
            "Research only; provider publication availability is unverified; not a health alert.",
        ]
    )
    readme.append(["GFS cycle", manifest["forecast_origin_utc"]])
    for cell in readme[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="17365D")
    readme.column_dimensions["A"].width = 24
    readme.column_dimensions["B"].width = 110
    for row in readme.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    wb.save(path)


def atomic_copy(source, destination):
    temp = destination.with_name(destination.name + ".tmp")
    shutil.copy2(source, temp)
    os.replace(temp, destination)


def publish_dashboard_mount():
    """Copy the fully validated batch into the directory mounted by Streamlit."""
    DASHBOARD_PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)
    for name in DASHBOARD_ARTIFACTS:
        source = PUBLISHED_DIR / name
        if not source.is_file():
            raise FileNotFoundError(f"Validated publication artifact is missing: {source}")
        atomic_copy(source, DASHBOARD_PUBLISHED_DIR / name)

    dashboard_daily, dashboard_manifest = load_daily_research_forecast(
        DASHBOARD_PUBLISHED_DIR / CSV_NAME,
        DASHBOARD_PUBLISHED_DIR / "run_manifest.json",
    )
    dashboard_periods, _ = load_period_research_forecast(
        DASHBOARD_PUBLISHED_DIR / PERIOD_CSV_NAME,
        DASHBOARD_PUBLISHED_DIR / CSV_NAME,
        DASHBOARD_PUBLISHED_DIR / "run_manifest.json",
    )
    if len(dashboard_daily) != 130 or len(dashboard_periods) != 780:
        raise ValueError("Streamlit dashboard mount validation failed.")
    return dashboard_daily, dashboard_periods, dashboard_manifest


def main():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    lock = OUTPUT_ROOT / ".daily_forecast_publish.lock"
    try:
        lock_handle = lock.open("x", encoding="utf-8")
    except FileExistsError:
        log("Another daily forecast job is active; skipping overlapping run.")
        return 0
    try:
        now = datetime.now(CAIRO)
        expected_start = (now.date() + timedelta(days=1)).isoformat()
        current_manifest = PUBLISHED_DIR / "run_manifest.json"
        if current_manifest.is_file():
            existing = json.loads(current_manifest.read_text(encoding="utf-8"))
            if (
                existing.get("target_date_start_cairo") == expected_start
                and existing.get("run_status") == "SUCCESS_RESEARCH_EMULATION_ONLY"
            ):
                try:
                    load_daily_research_forecast(PUBLISHED_DIR / CSV_NAME)
                    load_period_research_forecast(
                        PUBLISHED_DIR / PERIOD_CSV_NAME,
                        PUBLISHED_DIR / CSV_NAME,
                    )
                    dashboard_daily, dashboard_periods, dashboard_manifest = (
                        publish_dashboard_mount()
                    )
                    log(
                        "A validated forecast for {} is already published and synced "
                        "to Streamlit ({} daily rows, {} period predictions).".format(
                            expected_start, len(dashboard_daily), len(dashboard_periods)
                        )
                    )
                    return 0
                except Exception as exc:
                    log("Current batch failed validation; rebuilding: {}".format(exc))
        log(
            "Starting forecast for {} through {}.".format(
                expected_start, (now.date() + timedelta(days=5)).isoformat()
            )
        )
        result = run_forecast(output_root=OUTPUT_ROOT)
        run_dir = Path(result["run_directory"])
        manifest = json.loads(Path(result["manifest_path"]).read_text(encoding="utf-8"))
        if manifest["target_date_start_cairo"] != expected_start:
            raise ValueError(
                "Unexpected target start: " + manifest["target_date_start_cairo"]
            )
        if result["daily_aqi_rows"] != 130 or result["prediction_rows"] != 780:
            raise ValueError("Incomplete five-day model output.")
        rows = build_daily_table(run_dir)
        staging = OUTPUT_ROOT / ".current_publish_staging"
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        write_csv(staging / CSV_NAME, rows)
        write_xlsx(staging / XLSX_NAME, rows, manifest)
        shutil.copy2(
            run_dir / "pm25_pm10_five_day_research_predictions.csv",
            staging / PERIOD_CSV_NAME,
        )
        period_digest = sha256_file(staging / PERIOD_CSV_NAME)
        (staging / PERIOD_SHA_NAME).write_text(
            f"{period_digest}  {PERIOD_CSV_NAME}\n", encoding="ascii"
        )
        shutil.copy2(run_dir / "run_manifest.json", staging / "run_manifest.json")
        shutil.copy2(run_dir / "run_manifest.sha256", staging / "run_manifest.sha256")
        staged, _ = load_daily_research_forecast(staging / CSV_NAME)
        period_staged, _ = load_period_research_forecast(
            staging / PERIOD_CSV_NAME, staging / CSV_NAME
        )
        if len(staged) != 130 or staged["forecast_date"].nunique() != 5:
            raise ValueError("Staged daily publication validation failed.")
        if len(period_staged) != 780:
            raise ValueError("Staged period publication validation failed.")
        PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)
        for name in (CSV_NAME, XLSX_NAME, PERIOD_CSV_NAME, PERIOD_SHA_NAME):
            atomic_copy(staging / name, PUBLISHED_DIR / name)
        atomic_copy(staging / "run_manifest.json", PUBLISHED_DIR / "run_manifest.json")
        atomic_copy(
            staging / "run_manifest.sha256", PUBLISHED_DIR / "run_manifest.sha256"
        )
        published, final_manifest = load_daily_research_forecast(
            PUBLISHED_DIR / CSV_NAME
        )
        published_periods, _ = load_period_research_forecast(
            PUBLISHED_DIR / PERIOD_CSV_NAME, PUBLISHED_DIR / CSV_NAME
        )
        if len(published_periods) != 780:
            raise ValueError("Final published period predictions failed validation.")
        if len(published) != 130:
            raise ValueError("Final published data failed validation.")
        dashboard_daily, dashboard_periods, dashboard_manifest = (
            publish_dashboard_mount()
        )
        log(
            "Streamlit dashboard mount synced and revalidated ({} daily rows, {} "
            "period predictions).".format(
                len(dashboard_daily), len(dashboard_periods)
            )
        )
        log(
            "SUCCESS batch={} dates={}..{} governorates={} rows={} origin={}".format(
                final_manifest["forecast_batch_id"],
                final_manifest["target_date_start_cairo"],
                final_manifest["target_date_end_cairo"],
                published["governorate_name"].nunique(),
                len(published),
                final_manifest["forecast_origin_utc"],
            )
        )
        shutil.rmtree(staging, ignore_errors=True)
        return 0
    except Exception as exc:
        log("FAILED {}: {}".format(type(exc).__name__, exc))
        log(traceback.format_exc())
        return 1
    finally:
        lock_handle.close()
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
