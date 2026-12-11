import json

p = json.load(
    open("data/staging/ml_live_forecast_coverage_audit_20261209.json", encoding="utf-8")
)
for source, rows in p["sources"].items():
    print("\\n", source)
    dates = sorted({d["local_date"] for g in rows for d in g["days"]})
    variables = (
        ("us_aqi", "pm2_5")
        if source == "air_quality"
        else (
            "temperature_2m",
            "relative_humidity_2m",
            "wind_speed_10m",
            "precipitation",
        )
    )
    for date in dates:
        parts = []
        for var in variables:
            vals = [
                next(
                    (
                        d["valid"].get(var, 0)
                        for d in g["days"]
                        if d["local_date"] == date
                    ),
                    0,
                )
                for g in rows
            ]
            parts.append(f"{var}:{min(vals)}-{max(vals)}")
        print(date, " | ".join(parts))
