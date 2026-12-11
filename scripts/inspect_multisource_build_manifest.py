import json
from pathlib import Path

p = Path("data/processed/ml_multisource_v4/panel_manifest.json")
d = json.loads(p.read_text(encoding="utf-8"))
print("PANELS", len(d["panels"]), "WARNINGS", len(d.get("source_read_warnings", [])))
for x in d.get("source_read_warnings", [])[:12]:
    print(x)
for k in (
    "open_meteo_air_quality_bronze",
    "open_meteo_weather_bronze",
    "openaq_measurements_bronze",
):
    m = d["panels"][k]
    print(k, m["rows"], m["bytes"])
