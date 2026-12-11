from pathlib import Path

p = Path("scripts/train_cams_global_forecast_research_models_v3.py")
s = p.read_text(encoding="utf-8")
s = s.replace(
    "from shapely.geometry import Point, shape",
    "from shapely import contains_xy\nfrom shapely.geometry import shape",
)
start = s.index("def variable_array(")
end = s.index("\ndef build_pipeline(", start)
block = r"""
def variable_array(ds, name, lead_index, ref_index):
    if name not in ds.data_vars:
        return None
    da = ds[name]
    indexers = {}
    if "forecast_reference_time" in da.dims:
        indexers["forecast_reference_time"] = ref_index
    if "forecast_period" in da.dims:
        indexers["forecast_period"] = lead_index
    values = np.asarray(da.isel(indexers).values, dtype=float)
    if values.ndim != 2:
        raise ValueError(f"{name} expected 2D lat/lon slice, got {values.shape}")
    return values


def build_grid_masks(latitudes, longitudes, polygon_rows):
    grid_lon, grid_lat = np.meshgrid(longitudes, latitudes)
    return {
        row["name"]: contains_xy(row["geometry"], grid_lon, grid_lat)
        for row in polygon_rows
    }


def aggregate_grid(values, latitudes, masks):
    result = {}
    area_weights = np.broadcast_to(
        np.cos(np.deg2rad(latitudes))[:, None], values.shape
    )
    for name, mask in masks.items():
        selected = values[mask]
        finite = np.isfinite(selected)
        if finite.any():
            weights = area_weights[mask][finite]
            result[name] = float(np.average(selected[finite], weights=weights))
        else:
            result[name] = np.nan
    return result


def build_rows():
    polygons = load_polygons()
    files = sorted(DATA_DIR.glob("*.nc"))
    if len(files) != 8:
        raise RuntimeError(f"Expected 8 daily NetCDF files; found {len(files)}")
    records = []
    coverage = []
    masks = None
    expected_cycles = set()
    for path in files:
        with xr.open_dataset(path, decode_timedelta=True) as ds:
            required = ["pm2p5", "pm10", *WEATHER]
            missing = [name for name in required if name not in ds.data_vars]
            if missing:
                raise RuntimeError(f"{path.name}: missing variables {missing}")
            lat = np.asarray(ds["latitude"].values, dtype=float)
            lon = np.asarray(ds["longitude"].values, dtype=float)
            if masks is None:
                masks = build_grid_masks(lat, lon, polygons)
            steps = np.asarray(ds["forecast_period"].values)
            lead_hours = np.rint(steps / np.timedelta64(1, "h")).astype(int)
            lookup = {int(value): i for i, value in enumerate(lead_hours)}
            if not {0, *HORIZONS}.issubset(lookup):
                raise RuntimeError(f"{path.name}: missing one of leads {HORIZONS}")
            ref_times = np.asarray(ds["forecast_reference_time"].values).reshape(-1)
            if len(ref_times) != 2:
                raise RuntimeError(f"{path.name}: expected both 00/12 UTC cycles, got {len(ref_times)}")
            for ref_index, ref_value in enumerate(ref_times):
                ref = pd.Timestamp(ref_value)
                expected_cycles.add(ref.isoformat())
                arrays = {}
                for variable in required:
                    arrays[variable] = {
                        lead: variable_array(ds, variable, lookup[lead], ref_index)
                        for lead in [0, *HORIZONS]
                    }
                for variable in ["pm2p5", "pm10"]:
                    for lead in [0, *HORIZONS]:
                        arrays[variable][lead] = arrays[variable][lead] * 1e9
                init_features = {
                    "pm25_init_ug_m3": aggregate_grid(arrays["pm2p5"][0], lat, masks),
                    "pm10_init_ug_m3": aggregate_grid(arrays["pm10"][0], lat, masks),
                    "t2m_init_k": aggregate_grid(arrays["t2m"][0], lat, masks),
                    "d2m_init_k": aggregate_grid(arrays["d2m"][0], lat, masks),
                    "u10_init_ms": aggregate_grid(arrays["u10"][0], lat, masks),
                    "v10_init_ms": aggregate_grid(arrays["v10"][0], lat, masks),
                    "sp_init_pa": aggregate_grid(arrays["sp"][0], lat, masks),
                }
                targets = {
                    (pollutant, horizon): aggregate_grid(arrays[var][horizon], lat, masks)
                    for pollutant, var in POLLUTANTS.items()
                    for horizon in HORIZONS
                }
                day_of_year = ref.dayofyear
                cycle_hour = ref.hour
                for polygon in polygons:
                    gov = polygon["name"]
                    features = {key: value[gov] for key, value in init_features.items()}
                    if not all(np.isfinite(value) for value in features.values()):
                        continue
                    base = {
                        "run_file": path.name,
                        "init_time_utc": ref.isoformat(),
                        "init_date": ref.date().isoformat(),
                        "init_hour_utc": cycle_hour,
                        "governorate": gov,
                        "governorate_code": polygon["code"],
                        "latitude": float(polygon["geometry"].centroid.y),
                        "longitude": float(polygon["geometry"].centroid.x),
                        **features,
                        "doy_sin": math.sin(2 * math.pi * day_of_year / 365.25),
                        "doy_cos": math.cos(2 * math.pi * day_of_year / 365.25),
                        "cycle_hour_sin": math.sin(2 * math.pi * cycle_hour / 24),
                        "cycle_hour_cos": math.cos(2 * math.pi * cycle_hour / 24),
                    }
                    for (pollutant, horizon), values in targets.items():
                        target = values[gov]
                        if np.isfinite(target):
                            records.append({
                                **base,
                                "pollutant": pollutant,
                                "horizon_hours": horizon,
                                "target_valid_time_utc": (ref + pd.Timedelta(hours=horizon)).isoformat(),
                                "target_ug_m3": target,
                            })
                coverage.append({
                    "file": path.name,
                    "init_time_utc": ref.isoformat(),
                    "governorates_with_finite_pm25": sum(
                        np.isfinite(v) for v in targets[("PM25", 24)].values()
                    ),
                    "governorates_with_finite_pm10": sum(
                        np.isfinite(v) for v in targets[("PM10", 24)].values()
                    ),
                })
    if len(expected_cycles) != 16:
        raise RuntimeError(f"Expected 16 distinct initialization cycles; found {len(expected_cycles)}")
    frame = pd.DataFrame(records)
    if frame.empty:
        raise RuntimeError("No supervised samples were constructed")
    return frame, coverage

"""
s = s[:start] + block + s[end:]
p.write_text(s, encoding="utf-8")
print("MULTI_CYCLE_SPATIAL_PIPELINE_PATCHED")
