import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path("/opt/eaqi-analytics")
OUT = Path("/tmp/eaqi-analytics-output")
OUT.mkdir(parents=True, exist_ok=True)
p = json.loads((ROOT / "cams_eac4_snapshot.json").read_text(encoding="utf-8"))
if (
    p.get("validation_status") != "passed"
    or p.get("independent_monthly_verification") != "passed"
):
    raise RuntimeError("Gold snapshot validation gates failed.")
h = pd.DataFrame(p["hourly"])
d = pd.DataFrame(p["daily"])
m = pd.DataFrame(p["monthly"])
for f, cols in [
    (
        h,
        [
            "pm25_ug_m3",
            "effective_grid_cells",
            "spatial_coverage_percent",
            "valid_cell_count",
            "local_hour",
        ],
    ),
    (
        d,
        [
            "daily_mean_pm25_ug_m3",
            "daily_min_pm25_ug_m3",
            "daily_max_pm25_ug_m3",
            "observed_3hourly_instants",
            "temporal_coverage_percent",
            "mean_spatial_coverage_ratio",
            "mean_effective_grid_cells",
        ],
    ),
    (
        m,
        [
            "monthly_mean_daily_pm25_ug_m3",
            "monthly_min_daily_pm25_ug_m3",
            "monthly_max_daily_pm25_ug_m3",
            "observed_days",
            "complete_days",
            "expected_days",
            "monthly_temporal_coverage_ratio",
        ],
    ),
]:
    for c in cols:
        if c in f:
            f[c] = pd.to_numeric(f[c], errors="coerce")
h["valid_time_utc"] = pd.to_datetime(h["valid_time_utc"], errors="coerce")
h["valid_time_cairo"] = pd.to_datetime(h["valid_time_cairo"], errors="coerce")
d["local_date"] = pd.to_datetime(d["local_date"], errors="coerce")
for f in (h, d, m):
    f["governorate_code"] = f["governorate_code"].astype(str).str.zfill(2)
h["local_hour"] = pd.to_numeric(h["local_hour"], errors="coerce")
# Preserve missing values; do not impute or remove valid extremes.
nulls = (
    pd.DataFrame(
        {"hourly": h.isna().sum(), "daily": d.isna().sum(), "monthly": m.isna().sum()}
    )
    .fillna(0)
    .astype(int)
)
nulls.to_csv(OUT / "missingness_profile.csv")
h.to_csv(OUT / "prepared_hourly.csv", index=False)
d.to_csv(OUT / "prepared_daily.csv", index=False)
m.to_csv(OUT / "prepared_monthly.csv", index=False)


def desc(s):
    x = pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    if x.empty:
        return {"count": 0}
    return {
        "count": int(x.count()),
        "mean": float(x.mean()),
        "median": float(x.median()),
        "std": float(x.std()),
        "variance": float(x.var()),
        "min": float(x.min()),
        "p05": float(x.quantile(0.05)),
        "p25": float(x.quantile(0.25)),
        "p75": float(x.quantile(0.75)),
        "p95": float(x.quantile(0.95)),
        "max": float(x.max()),
        "skewness": float(x.skew()),
    }


stats = {
    "hourly_pm25": desc(h.pm25_ug_m3),
    "daily_pm25": desc(d.daily_mean_pm25_ug_m3),
    "monthly_governorate_pm25": desc(m.monthly_mean_daily_pm25_ug_m3),
    "spatial_coverage_pct": desc(h.spatial_coverage_percent),
    "effective_grid_cells": desc(h.effective_grid_cells),
}
(OUT / "statistical_summary.json").write_text(
    json.dumps(stats, indent=2), encoding="utf-8"
)
# Spatial profile and ranking
gov = h.groupby(["governorate_code", "governorate_name"], as_index=False).agg(
    mean_pm25=("pm25_ug_m3", "mean"),
    median_pm25=("pm25_ug_m3", "median"),
    std_pm25=("pm25_ug_m3", "std"),
    min_pm25=("pm25_ug_m3", "min"),
    max_pm25=("pm25_ug_m3", "max"),
    observations=("pm25_ug_m3", "count"),
    mean_coverage_pct=("spatial_coverage_percent", "mean"),
    mean_effective_cells=("effective_grid_cells", "mean"),
)
gov["rank_high_to_low"] = gov.mean_pm25.rank(method="min", ascending=False).astype(
    "Int64"
)
gov = gov.sort_values("mean_pm25", ascending=False)
gov.to_csv(OUT / "governorate_analytics.csv", index=False)
# Temporal profiles
th = (
    h.groupby("local_hour", as_index=False)
    .agg(
        mean_pm25=("pm25_ug_m3", "mean"),
        median_pm25=("pm25_ug_m3", "median"),
        std_pm25=("pm25_ug_m3", "std"),
        observations=("pm25_ug_m3", "count"),
    )
    .sort_values("local_hour")
)
th.to_csv(OUT / "temporal_hour_profile.csv", index=False)
daily = (
    d.groupby("local_date", as_index=False)
    .agg(
        mean_pm25=("daily_mean_pm25_ug_m3", "mean"),
        median_pm25=("daily_mean_pm25_ug_m3", "median"),
        min_pm25=("daily_min_pm25_ug_m3", "min"),
        max_pm25=("daily_max_pm25_ug_m3", "max"),
        complete_governorates=(
            "daily_quality_status",
            lambda x: int((x == "COMPLETE").sum()),
        ),
        mean_temporal_coverage_pct=("temporal_coverage_percent", "mean"),
    )
    .sort_values("local_date")
)
daily.to_csv(OUT / "daily_egypt_profile.csv", index=False)
period = h.groupby(["local_period_code", "local_period_label"], as_index=False).agg(
    mean_pm25=("pm25_ug_m3", "mean"),
    median_pm25=("pm25_ug_m3", "median"),
    observations=("pm25_ug_m3", "count"),
)
period.to_csv(OUT / "local_period_profile.csv", index=False)
# Outlier flags only; retain every source record.
q1, q3 = h.pm25_ug_m3.quantile([0.25, 0.75])
iqr = q3 - q1
h["outlier_iqr_global"] = (h.pm25_ug_m3 < q1 - 1.5 * iqr) | (
    h.pm25_ug_m3 > q3 + 1.5 * iqr
)
gb = h.groupby("governorate_code").pm25_ug_m3.agg(
    q1=lambda x: x.quantile(0.25), q3=lambda x: x.quantile(0.75)
)
gb["iqr"] = gb.q3 - gb.q1
h = h.join(gb, on="governorate_code")
h["outlier_iqr_governorate"] = (h.pm25_ug_m3 < h.q1 - 1.5 * h.iqr) | (
    h.pm25_ug_m3 > h.q3 + 1.5 * h.iqr
)
out = h[h.outlier_iqr_global | h.outlier_iqr_governorate]
out[
    [
        "valid_time_utc",
        "valid_time_cairo",
        "local_date",
        "governorate_code",
        "governorate_name",
        "pm25_ug_m3",
        "outlier_iqr_global",
        "outlier_iqr_governorate",
    ]
].to_csv(OUT / "outlier_review.csv", index=False)
# Available correlations are PM2.5 vs spatial-support/quality fields only.
corr_cols = [
    "pm25_ug_m3",
    "effective_grid_cells",
    "spatial_coverage_percent",
    "valid_cell_count",
]
pear = h[corr_cols].corr(method="pearson", min_periods=30)
spear = h[corr_cols].corr(method="spearman", min_periods=30)
pear.to_csv(OUT / "correlation_pearson.csv")
spear.to_csv(OUT / "correlation_spearman.csv")
expected = 31 * 8 * 27
unique = int(h[["valid_time_utc", "governorate_code"]].drop_duplicates().shape[0])
kpi = {
    "period_start": p.get("period_start"),
    "period_end": p.get("period_end"),
    "timezone": p.get("reporting_timezone"),
    "hourly_rows": len(h),
    "daily_rows": len(d),
    "monthly_rows": len(m),
    "governorates": int(h.governorate_code.nunique()),
    "days": int(h.local_date.nunique()),
    "expected_hourly_keys": expected,
    "unique_hourly_keys": unique,
    "hourly_key_coverage_pct": unique / expected * 100,
    "duplicate_key_rows": int(
        h.duplicated(["valid_time_utc", "governorate_code"], keep=False).sum()
    ),
    "pm25_nulls": int(h.pm25_ug_m3.isna().sum()),
    "pm25_negative": int((h.pm25_ug_m3 < 0).sum()),
    "daily_complete": int((d.daily_quality_status == "COMPLETE").sum()),
    "monthly_complete": int((m.monthly_quality_status == "COMPLETE").sum()),
    "outlier_global_iqr": int(h.outlier_iqr_global.sum()),
    "outlier_governorate_iqr": int(h.outlier_iqr_governorate.sum()),
    "feature_scope": "No meteorological predictors in this CAMS snapshot; only PM2.5, time, governorate and spatial-support/quality variables.",
    "correlation_scope": "Descriptive QA correlations only; not weather relationships or causal effects.",
    "ml_readiness": "PARTIAL_NOT_READY_FOR_PRODUCTION_TRAINING",
    "ml_blockers": [
        "Only January 2024 is included in this verified snapshot.",
        "Meteorological predictors are absent.",
        "CAMS EAC4 reanalysis is not independent ground truth.",
        "Forecast-vintage and leakage-safe feature/label alignment must be qualified separately.",
    ],
}
(OUT / "analytics_kpis.json").write_text(json.dumps(kpi, indent=2), encoding="utf-8")
# Interactive charts are rendered in Streamlit from the exported analytical tables.
top = gov.head(3)[["governorate_name", "mean_pm25"]].to_dict("records")
bottom = gov.tail(3)[["governorate_name", "mean_pm25"]].to_dict("records")
peak = th.loc[th.mean_pm25.idxmax()].to_dict()
low = th.loc[th.mean_pm25.idxmin()].to_dict()
report = f"""# EAQI CAMS EAC4 Analytics Report

## Scope and provenance
Period: {p.get("period_start")} to {p.get("period_end")}; timezone: {p.get("reporting_timezone")}.
Snapshot validation: {p.get("validation_status")}; independent monthly verification: {p.get("independent_monthly_verification")}.
CAMS EAC4 is atmospheric reanalysis, not ground-station observation and not a forecast.

## Data preparation and quality
Hourly rows: {len(h):,}; daily rows: {len(d):,}; monthly governorate rows: {len(m):,}.
Governorates: {h.governorate_code.nunique()}/27; days: {h.local_date.nunique()}/31.
Unique expected hourly governorate keys: {unique:,}/{expected:,} ({unique / expected * 100:.2f}%).
Duplicate key rows: {kpi["duplicate_key_rows"]}; null PM2.5: {kpi["pm25_nulls"]}; negative PM2.5: {kpi["pm25_negative"]}.
Complete daily governorate records: {kpi["daily_complete"]}/{len(d)}; complete monthly governorates: {kpi["monthly_complete"]}/{len(m)}.
No missing-value imputation or outlier deletion was performed.

## Descriptive statistics
Hourly mean: {stats["hourly_pm25"]["mean"]:.2f}; median: {stats["hourly_pm25"]["median"]:.2f}; standard deviation: {stats["hourly_pm25"]["std"]:.2f} µg/m³.
5th–95th percentile: {stats["hourly_pm25"]["p05"]:.2f}–{stats["hourly_pm25"]["p95"]:.2f}; range: {stats["hourly_pm25"]["min"]:.2f}–{stats["hourly_pm25"]["max"]:.2f} µg/m³.

## Spatial findings
Highest three governorate means: {json.dumps(top, ensure_ascii=False)}.
Lowest three governorate means: {json.dumps(bottom, ensure_ascii=False)}.

## Temporal findings
Highest mean Cairo local-hour profile: {peak["local_hour"]} ({peak["mean_pm25"]:.2f} µg/m³).
Lowest mean Cairo local-hour profile: {low["local_hour"]} ({low["mean_pm25"]:.2f} µg/m³).
Only one month is available; seasonal and year-over-year conclusions are not supported.

## Outlier review
Global IQR flags: {kpi["outlier_global_iqr"]}; governorate-specific IQR flags: {kpi["outlier_governorate_iqr"]}. Flags are for review, not deletion; high values may represent real pollution events.

## Correlation and feature analysis
Pearson and Spearman matrices cover PM2.5 and spatial-support fields only. They are QA diagnostics, not meteorological relationships or causal evidence. No weather predictors are present in this snapshot. Time and governorate are contextual candidate features; coverage/effective-grid fields should be treated as quality metadata unless a justified prediction design proves otherwise.

## ML readiness
PARTIAL — this snapshot alone is not sufficient for production model training. Blockers: single-month coverage; no meteorological predictors; reanalysis is not independent ground truth; forecast-vintage and leakage-safe feature/label pairing require separate qualification.

## Artifacts
Prepared hourly/daily/monthly CSVs, missingness profile, statistical summary, KPI JSON, governorate and temporal profiles, outlier review, Pearson/Spearman matrices, Interactive visualizations are rendered in Streamlit from the exported analytical tables.
"""
(OUT / "ANALYTICS_REPORT.md").write_text(report, encoding="utf-8")
print(
    json.dumps(
        {
            "status": "PASS",
            "output_dir": str(OUT),
            "files": sorted(x.name for x in OUT.iterdir()),
            "kpis": kpi,
        },
        indent=2,
    )
)
