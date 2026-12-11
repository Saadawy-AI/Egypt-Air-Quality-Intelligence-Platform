import json
from pathlib import Path
import pandas as pd

r = Path("data/processed/ml_multisource_v4")
m = json.loads((r / "panel_manifest.json").read_text())
for name in [
    "openaq_station_pm25",
    "openaq_station_weather",
    "open_meteo_air_quality_bronze",
    "open_meteo_weather_bronze",
    "cams_global_forecast_20261110_20261117_v3_forecast_panel",
    "cams_global_forecast_20261118_20261125_v1_forecast_panel",
]:
    p = Path(m["panels"][name]["file"])
    d = pd.read_parquet(p)
    print("\n", name, d.shape)
    print(list(d.columns))
    print(d.head(1).to_dict(orient="records"))
