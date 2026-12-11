"""Daily AQI derivation from complete 6h/6h/12h PM forecast periods.

Research-only: applies US EPA PM2.5/PM10 24-hour breakpoints. It is not an
Egyptian official AQI declaration and requires all three period predictions.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

PERIOD_HOURS = {"MORNING": 6.0, "MIDDAY": 6.0, "EVENING_NIGHT": 12.0}
# US EPA AQI breakpoints, 24-hour PM concentrations (ug/m3), 2024 PM2.5 table.
BREAKPOINTS = {
    "PM25": [
        (0.0, 9.0, 0, 50),
        (9.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 125.4, 151, 200),
        (125.5, 225.4, 201, 300),
        (225.5, 325.4, 301, 500),
    ],
    "PM10": [
        (0, 54, 0, 50),
        (55, 154, 51, 100),
        (155, 254, 101, 150),
        (255, 354, 151, 200),
        (355, 424, 201, 300),
        (425, 604, 301, 500),
    ],
}
CATEGORIES = [
    (50, "Good"),
    (100, "Moderate"),
    (150, "Unhealthy for Sensitive Groups"),
    (200, "Unhealthy"),
    (300, "Very Unhealthy"),
    (500, "Hazardous"),
]


def _subindex(pollutant: str, concentration: float) -> tuple[int, str]:
    if not np.isfinite(concentration) or concentration < 0:
        raise ValueError("Daily PM concentration must be finite and non-negative")
    # EPA truncation convention before breakpoint interpolation.
    c = (
        float(np.floor(concentration * 10) / 10)
        if pollutant == "PM25"
        else float(np.floor(concentration))
    )
    bands = BREAKPOINTS[pollutant]
    for clo, chi, ilo, ihi in bands:
        if clo <= c <= chi:
            value = round((ihi - ilo) / (chi - clo) * (c - clo) + ilo)
            category = next(name for upper, name in CATEGORIES if value <= upper)
            return int(value), category
    # EPA method extends the last breakpoint pair above the upper bound.
    clo, chi, ilo, ihi = bands[-1]
    value = round((ihi - ilo) / (chi - clo) * (c - clo) + ilo)
    return int(value), "Hazardous"


def calculate_daily_aqi(predictions: pd.DataFrame) -> pd.DataFrame:
    frame = predictions.copy()
    if "forecast_date" not in frame.columns and "period_start_date" in frame.columns:
        frame = frame.rename(columns={"period_start_date": "forecast_date"})
    if "period_code" not in frame.columns and "period" in frame.columns:
        frame = frame.rename(columns={"period": "period_code"})
    required = {
        "governorate_code",
        "forecast_date",
        "period_code",
        "pollutant",
        "prediction_ug_m3",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Missing columns: {missing}")
    frame["period_code"] = frame["period_code"].astype(str).str.upper()
    frame["pollutant"] = frame["pollutant"].astype(str).str.upper()
    if not set(frame["period_code"]).issubset(PERIOD_HOURS):
        raise ValueError("Unexpected period_code")
    if not set(frame["pollutant"]).issubset(BREAKPOINTS):
        raise ValueError("Only PM25 and PM10 are supported")
    frame["prediction_ug_m3"] = pd.to_numeric(frame["prediction_ug_m3"], errors="raise")
    if (
        not np.isfinite(frame["prediction_ug_m3"]).all()
        or (frame["prediction_ug_m3"] < 0).any()
    ):
        raise ValueError("Predictions must be finite and non-negative")
    keys = ["governorate_code", "forecast_date", "pollutant"]
    if frame.duplicated(keys + ["period_code"]).any():
        raise ValueError("Duplicate governorate/date/pollutant/period rows")
    expected = set(PERIOD_HOURS)
    rows = []
    for key, group in frame.groupby(keys, sort=True):
        if set(group["period_code"]) != expected or len(group) != 3:
            raise ValueError(f"Incomplete 24h periods for {key}; no AQI emitted")
        hours = group["period_code"].map(PERIOD_HOURS).to_numpy(dtype=float)
        values = group["prediction_ug_m3"].to_numpy(dtype=float)
        daily_mean = float(np.average(values, weights=hours))
        pollutant = key[2]
        sub, category = _subindex(pollutant, daily_mean)
        rows.append(
            {
                "governorate_code": key[0],
                "forecast_date": key[1],
                "pollutant": pollutant,
                "daily_mean_24h_ug_m3": daily_mean,
                "sub_index": sub,
                "sub_index_category": category,
            }
        )
    subindices = pd.DataFrame(rows)
    if subindices.empty:
        return pd.DataFrame(
            columns=[
                "governorate_code",
                "forecast_date",
                "aqi",
                "aqi_category",
                "dominant_pollutant",
                "aqi_standard",
                "averaging_period_hours",
                "target_semantics",
            ]
        )
    output = []
    for key, group in subindices.groupby(
        ["governorate_code", "forecast_date"], sort=True
    ):
        winner = group.sort_values(
            ["sub_index", "pollutant"], ascending=[False, True]
        ).iloc[0]
        aqi = int(winner["sub_index"])
        category = (
            next(name for upper, name in CATEGORIES if aqi <= upper)
            if aqi <= 500
            else "Hazardous"
        )
        output.append(
            {
                "governorate_code": key[0],
                "forecast_date": key[1],
                "aqi": aqi,
                "aqi_category": category,
                "dominant_pollutant": winner["pollutant"],
                "pm25_daily_mean_24h_ug_m3": (
                    float(
                        group.loc[
                            group.pollutant.eq("PM25"), "daily_mean_24h_ug_m3"
                        ].iloc[0]
                    )
                    if group.pollutant.eq("PM25").any()
                    else np.nan
                ),
                "pm10_daily_mean_24h_ug_m3": (
                    float(
                        group.loc[
                            group.pollutant.eq("PM10"), "daily_mean_24h_ug_m3"
                        ].iloc[0]
                    )
                    if group.pollutant.eq("PM10").any()
                    else np.nan
                ),
                "aqi_standard": "US_EPA_AQI_2024_PM_BREAKPOINTS",
                "averaging_period_hours": 24,
                "target_semantics": "CAMS_EAC4_RESEARCH_EMULATION_NOT_GROUND_OBSERVATION",
            }
        )
    return pd.DataFrame(output)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Derive daily 24-hour research AQI from PM period forecasts."
    )
    parser.add_argument("--input-csv", required=True, type=Path)
    parser.add_argument("--output-csv", required=True, type=Path)
    args = parser.parse_args()
    result = calculate_daily_aqi(pd.read_csv(args.input_csv))
    args.output_csv.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output_csv, index=False, encoding="utf-8-sig")
    print(
        json.dumps(
            {
                "status": "SUCCESS_RESEARCH_AQI_ONLY",
                "input_rows": len(pd.read_csv(args.input_csv)),
                "output_rows": len(result),
                "aqi_rows": len(result),
                "output_csv": str(args.output_csv.resolve()),
                "operational_or_official_egypt_aqi": False,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
