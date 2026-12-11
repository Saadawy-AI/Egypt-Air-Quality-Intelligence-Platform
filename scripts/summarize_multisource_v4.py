import json
import collections
from pathlib import Path

d = json.loads(
    Path("data/processed/ml_multisource_v4/panel_manifest.json").read_text(
        encoding="utf-8"
    )
)
print("TOTAL_PANEL_ROWS", sum(x["rows"] for x in d["panels"].values()))
print(
    "WARNING_TYPES",
    dict(
        collections.Counter(
            x["error"].split(":", 1)[0] for x in d["source_read_warnings"]
        )
    ),
)
for p in (
    "open_meteo_air_quality_bronze",
    "open_meteo_weather_bronze",
    "openaq_measurements_bronze",
):
    x = d["panels"][p]
    print(p, "rows", x["rows"], "size", x["bytes"])
