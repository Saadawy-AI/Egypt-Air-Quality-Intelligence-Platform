from __future__ import annotations
import json
from pathlib import Path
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
BASE = ROOT / "data/staging/research"
PM25 = BASE / "cams_eac4_multiseason_2025/governorate_pm25_3period_all_months.csv"
PM10 = BASE / "cams_eac4_pm10_multiseason_2025/governorate_pm10_3period_all_months.csv"
OUT = BASE / "cams_eac4_pm25_pm10_cross_pollutant_audit.json"
KEYS = ["source_month", "governorate_code", "period_start_date", "period"]


def main():
    p25 = pd.read_csv(PM25)
    p10 = pd.read_csv(PM10)
    paired = p25.merge(
        p10,
        on=KEYS,
        how="outer",
        suffixes=("_pm25", "_pm10"),
        indicator=True,
        validate="one_to_one",
    )
    if not (paired["_merge"] == "both").all():
        raise ValueError("PM2.5 and PM10 period keys do not align")
    if (paired["is_complete_pm25"] != paired["is_complete_pm10"]).any():
        raise ValueError("Pollutant completeness masks differ")
    complete = paired[paired["is_complete_pm25"]].copy()
    if complete[["pm25_mean_ug_m3", "pm10_mean_ug_m3"]].isna().any().any():
        raise ValueError("Complete paired target rows contain null concentrations")
    delta = complete["pm10_mean_ug_m3"] - complete["pm25_mean_ug_m3"]
    violations = int((delta < -1e-8).sum())
    if violations:
        raise ValueError(f"PM10 below PM2.5 for {violations} complete period rows")
    ratio = complete["pm10_mean_ug_m3"] / complete["pm25_mean_ug_m3"]
    result = {
        "status": "RESEARCH_ONLY_INTERNAL_CONSISTENCY_CHECK",
        "join_keys": KEYS,
        "pm25_rows": int(len(p25)),
        "pm10_rows": int(len(p10)),
        "paired_rows": int(len(paired)),
        "complete_paired_rows": int(len(complete)),
        "incomplete_paired_rows": int((~paired["is_complete_pm25"]).sum()),
        "completeness_mismatches": int(
            (paired["is_complete_pm25"] != paired["is_complete_pm10"]).sum()
        ),
        "pm10_below_pm25_violations": violations,
        "pm10_minus_pm25_min_ug_m3": float(delta.min()),
        "pm10_to_pm25_ratio_percentiles": {
            str(k): float(v)
            for k, v in ratio.quantile([0, 0.01, 0.5, 0.95, 0.99, 1]).items()
        },
        "pm25_complete_min_max_ug_m3": [
            float(complete["pm25_mean_ug_m3"].min()),
            float(complete["pm25_mean_ug_m3"].max()),
        ],
        "pm10_complete_min_max_ug_m3": [
            float(complete["pm10_mean_ug_m3"].min()),
            float(complete["pm10_mean_ug_m3"].max()),
        ],
        "interpretation": "Internal physical consistency check only; not independent observational validation or a training approval.",
    }
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("CROSS_POLLUTANT_AUDIT: PASSED")
    print("PAIRED_COMPLETE_ROWS:", result["complete_paired_rows"])
    print("COMPLETENESS_MISMATCHES:", result["completeness_mismatches"])
    print("PM10_BELOW_PM25_VIOLATIONS:", result["pm10_below_pm25_violations"])
    print(
        "PM10_PM25_RATIO_P50:",
        round(result["pm10_to_pm25_ratio_percentiles"]["0.5"], 6),
    )
    print("OUTPUT:", OUT)


if __name__ == "__main__":
    main()
