from pathlib import Path

for p in Path("testing/unit").rglob("*.py"):
    s = p.read_text(encoding="utf-8", errors="ignore")
    if any(
        x in s
        for x in [
            "get_governorate_data",
            "get_governorate_weather",
            "OpenMeteoAirQualityClient",
            "OpenMeteoWeatherClient",
        ]
    ):
        print("\n###", p)
        for i, line in enumerate(s.splitlines(), 1):
            if any(
                x in line
                for x in [
                    "get_governorate_data",
                    "get_governorate_weather",
                    "OpenMeteoAirQualityClient",
                    "OpenMeteoWeatherClient",
                    "_get(",
                ]
            ):
                print(i, line)
