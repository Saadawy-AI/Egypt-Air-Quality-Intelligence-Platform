from pathlib import Path
import json
import pandas as pd
import numpy as np

R = Path(__file__).resolve().parents[2]
BASE = R / "data/staging/research"
COHORTS = {
    "2024_leap_corrected": (
        BASE
        / "cams_eac4_full_year_2024/governorate_pm25_3period_yearwide_leap_corrected.csv",
        BASE
        / "cams_eac4_pm10_full_year_2024/governorate_pm10_3period_yearwide_leap_corrected.csv",
    ),
    "2025_full_year": (
        BASE / "cams_eac4_full_year_2025/governorate_pm25_3period_yearwide.csv",
        BASE / "cams_eac4_pm10_full_year_2025/governorate_pm10_3period_yearwide.csv",
    ),
}
KEYS = ["year", "governorate_code", "period_start_date", "period"]
for name, (f25, f10) in COHORTS.items():
    p25 = pd.read_csv(f25)
    p10 = pd.read_csv(f10)
    m = p25.merge(
        p10,
        on=KEYS,
        how="outer",
        suffixes=("_pm25", "_pm10"),
        indicator=True,
        validate="one_to_one",
    )
    if not (m["_merge"] == "both").all():
        raise ValueError(f"{name}: unmatched keys {(m._merge != 'both').sum()}")
    mismatch = int(
        (m.is_complete_pm25.astype(bool) != m.is_complete_pm10.astype(bool)).sum()
    )
    c = m[m.is_complete_pm25.astype(bool)].copy()
    delta = c.pm10_mean_ug_m3 - c.pm25_mean_ug_m3
    violations = int((delta < -1e-8).sum())
    ratio = c.pm10_mean_ug_m3 / c.pm25_mean_ug_m3.replace(0, np.nan)
    result = {
        "status": "RESEARCH_ONLY_INTERNAL_CONSISTENCY_CHECK",
        "cohort": name,
        "pm25_rows": len(p25),
        "pm10_rows": len(p10),
        "paired_rows": len(m),
        "complete_paired_periods": len(c),
        "incomplete_paired_periods": int((~m.is_complete_pm25.astype(bool)).sum()),
        "completeness_mismatches": mismatch,
        "pm10_below_pm25_violations": violations,
        "pm10_minus_pm25_min_ug_m3": float(delta.min()),
        "pm10_to_pm25_ratio_percentiles": {
            str(k): float(v)
            for k, v in ratio.quantile([0, 0.01, 0.5, 0.95, 0.99, 1]).items()
        },
        "pm25_range_ug_m3": [
            float(c.pm25_mean_ug_m3.min()),
            float(c.pm25_mean_ug_m3.max()),
        ],
        "pm10_range_ug_m3": [
            float(c.pm10_mean_ug_m3.min()),
            float(c.pm10_mean_ug_m3.max()),
        ],
        "interpretation": "Internal model-field consistency only; not independent observational validation or training approval.",
    }
    out = BASE / f"cams_eac4_{name}_cross_pollutant_audit.json"
    out.write_text(json.dumps(result, indent=2))
    print(name, json.dumps(result, sort_keys=True))
