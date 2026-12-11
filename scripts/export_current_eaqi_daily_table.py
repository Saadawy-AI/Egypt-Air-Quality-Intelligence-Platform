from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

RUN_DIR = Path(
    r"D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform\data\processed\current_research_forecasts\eaqi_20261211_5day_gfs_20261210T0000Z"
)
FEATURES = RUN_DIR / "current_noaa_gfs_model_features.csv"
DAILY = RUN_DIR / "daily_aqi_research_24h.csv"
CSV_OUT = RUN_DIR / "current_eaqi_daily_pm25_pm10_aqi_5day_all_governorates.csv"
XLSX_OUT = RUN_DIR / "current_eaqi_daily_pm25_pm10_aqi_5day_all_governorates.xlsx"

with FEATURES.open("r", encoding="utf-8-sig", newline="") as f:
    governorates = {}
    for row in csv.DictReader(f):
        governorates[row["governorate_code"]] = row["governorate_name"]

with DAILY.open("r", encoding="utf-8-sig", newline="") as f:
    source_rows = list(csv.DictReader(f))

rows = []
for r in source_rows:
    code = r["governorate_code"]
    rows.append(
        {
            "governorate_code": code,
            "governorate_name": governorates.get(code, f"Governorate {code}"),
            "forecast_date": r["forecast_date"],
            "PM25_daily_mean_24h_ug_m3": round(
                float(r["pm25_daily_mean_24h_ug_m3"]), 2
            ),
            "PM10_daily_mean_24h_ug_m3": round(
                float(r["pm10_daily_mean_24h_ug_m3"]), 2
            ),
            "AQI_24h": int(r["aqi"]),
            "AQI_category": r["aqi_category"],
            "dominant_pollutant": r["dominant_pollutant"],
            "AQI_method": r["aqi_standard"],
        }
    )

fieldnames = list(rows[0].keys())
with CSV_OUT.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

wb = Workbook()
ws = wb.active
ws.title = "Daily Forecast"
ws.append(fieldnames)
for row in rows:
    ws.append([row[k] for k in fieldnames])
ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions
ws.row_dimensions[1].height = 28
for cell in ws[1]:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="17365D")
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
for col_idx, width in enumerate([16, 22, 16, 22, 22, 12, 32, 22, 32], start=1):
    ws.column_dimensions[get_column_letter(col_idx)].width = width
for row in ws.iter_rows(min_row=2):
    for cell in row:
        cell.alignment = Alignment(vertical="center")
    for cell in (row[3], row[4]):
        cell.number_format = "0.00"

notes = wb.create_sheet("Read Me")
notes_data = [
    ["Field", "Interpretation"],
    [
        "Coverage",
        "26 Egypt governorates; Damietta excluded; 5 dates (2026-12-11 through 2026-12-15).",
    ],
    [
        "PM values",
        "24-hour daily mean concentrations in micrograms per cubic meter, weighted from the 6h, 6h, and 12h model periods.",
    ],
    [
        "AQI",
        "Derived daily index using US EPA 2024 PM breakpoints; not an official Egyptian AQI.",
    ],
    [
        "Target semantics",
        "Model estimates emulate CAMS EAC4 modeled-reanalysis targets; they are not ground-monitor observations.",
    ],
    [
        "Operational status",
        "Research emulation only. Provider issue-time availability was not verified; not operationally eligible and not a public-health alert.",
    ],
    ["Forecast cycle", "NOAA/NCEP GFS 0.25 degree, initialized 2026-12-10 00:00 UTC."],
]
for row in notes_data:
    notes.append(row)
notes.freeze_panes = "A2"
notes.column_dimensions["A"].width = 24
notes.column_dimensions["B"].width = 110
for cell in notes[1]:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="17365D")
for row in notes.iter_rows(min_row=2):
    for cell in row:
        cell.alignment = Alignment(vertical="top", wrap_text=True)
    notes.row_dimensions[row[0].row].height = 32

wb.save(XLSX_OUT)
print(f"rows={len(rows)}")
print(f"governorates={len({r['governorate_code'] for r in rows})}")
print(f"dates={len({r['forecast_date'] for r in rows})}")
print(f"csv={CSV_OUT}")
print(f"xlsx={XLSX_OUT}")
print("sample_governorates=" + ", ".join(sorted(governorates[k] for k in governorates)))
