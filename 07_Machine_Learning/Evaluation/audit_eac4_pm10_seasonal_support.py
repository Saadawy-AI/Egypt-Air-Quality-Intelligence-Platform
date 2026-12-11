"""Descriptive support audit for PM10 seasonal regime shifts; no model fitting."""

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
MANIFEST = (
    ROOT
    / "data/staging/research/cams_eac4_reanalysis_feature_candidates_v1/manifest.json"
)


def main():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    parquet = ROOT / manifest["outputs"]["parquet"]["path"]
    data = pd.read_parquet(parquet)
    if len(data) != manifest["outputs"]["parquet"]["rows"]:
        raise RuntimeError("Parquet row count does not match manifest.")
    if set(data["pollutant"].unique()) != {"PM25", "PM10"}:
        raise RuntimeError("Unexpected pollutant domain.")
    data["period_start_date"] = pd.to_datetime(
        data["period_start_date"], errors="raise"
    )
    data["quarter"] = data["period_start_date"].dt.to_period("Q").astype(str)
    pm10 = data.loc[data.pollutant.eq("PM10")].copy()
    qstats = (
        pm10.groupby("quarter")
        .value.agg(
            rows="size",
            mean="mean",
            median="median",
            std="std",
            q10=lambda x: x.quantile(0.10),
            q90=lambda x: x.quantile(0.90),
            minimum="min",
            maximum="max",
        )
        .reset_index()
    )
    gov = (
        pm10[pm10.quarter.isin(["2024Q1", "2024Q2", "2024Q3"])]
        .groupby(["governorate_code", "governorate_name", "quarter"])
        .value.agg(rows="size", mean="mean", median="median", std="std")
        .reset_index()
    )
    wide = gov.pivot(
        index=["governorate_code", "governorate_name"],
        columns="quarter",
        values=["rows", "mean", "median"],
    )
    wide.columns = [f"{a}_{b}" for a, b in wide.columns]
    wide = wide.reset_index()
    wide["q3_vs_q1q2_mean_delta"] = wide["mean_2024Q3"] - (
        (
            wide["mean_2024Q1"] * wide["rows_2024Q1"]
            + wide["mean_2024Q2"] * wide["rows_2024Q2"]
        )
        / (wide["rows_2024Q1"] + wide["rows_2024Q2"])
    )
    wide["q3_to_q1q2_mean_ratio"] = wide["mean_2024Q3"] / (
        (
            wide["mean_2024Q1"] * wide["rows_2024Q1"]
            + wide["mean_2024Q2"] * wide["rows_2024Q2"]
        )
        / (wide["rows_2024Q1"] + wide["rows_2024Q2"])
    )
    features = manifest["feature_columns"]
    fstats = pm10.groupby("quarter")[features].agg(["mean", "std"]).reset_index()
    out = (
        ROOT
        / "07_Machine_Learning/Models/research/eac4_reanalysis"
        / manifest["data_snapshot_id"]
        / "support_audit"
    )
    out.mkdir(parents=True, exist_ok=True)
    qstats.to_csv(out / "pm10_quarterly_target_support.csv", index=False)
    wide.sort_values("q3_vs_q1q2_mean_delta").to_csv(
        out / "pm10_governorate_q3_regime_support.csv", index=False
    )
    fstats.to_csv(out / "pm10_quarterly_feature_support.csv", index=False)
    report = [
        "# PM10 Seasonal Regime and Support Audit",
        "",
        "- Scope: descriptive audit of the approved CAMS EAC4 research cohort only.",
        "- No model fitting, tuning, feature selection, target modification, or production action.",
        "- Target is modeled reanalysis, not ground-monitor truth; point-in-time availability remains unverified.",
        "",
        "## Quarterly PM10 target distribution",
        "",
        qstats.round(4).to_markdown(index=False),
        "",
        "## Governorate-level Q3 2024 shift versus weighted Q1-Q2 2024",
        "",
        wide.sort_values("q3_vs_q1q2_mean_delta").round(4).to_markdown(index=False),
        "",
        "## Interpretation guardrails",
        "",
        "- A common Q3 decrease across governorates would support a broad seasonal/cohort regime-shift hypothesis, not establish a physical cause.",
        "- Large governorate-specific deviations may reflect spatial heterogeneity, model representation limits, or source aggregation effects; they are not proof of bad data.",
        "- Quarterly feature summaries are descriptive only and must not be used to select features against already-reported folds.",
        "- Preserve a genuinely new untouched future period for any subsequent candidate comparison.",
    ]
    (out / "PM10_SEASONAL_SUPPORT_AUDIT.md").write_text(
        "\n".join(report) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "rows": len(pm10),
                "quarters": qstats.to_dict(orient="records"),
                "governorate_rows": len(wide),
                "output_dir": str(out),
            },
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
