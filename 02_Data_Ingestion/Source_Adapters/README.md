# Source Adapters

Provider-specific HTTP/API clients. Adapters retrieve provider payloads and preserve request/response lineage; they do not own source governance or pipeline orchestration.

## Implemented adapters
- [OpenAQ](./openaq/)
- [Open-Meteo Air Quality / CAMS Global](./open_meteo_air_quality/)
- [Open-Meteo Weather](./open_meteo_weather/)

Source identity and qualification live in [01_Data_Sources/Registry](../../01_Data_Sources/Registry/). Collectors and normalization remain under [Collectors](../Collectors/).
