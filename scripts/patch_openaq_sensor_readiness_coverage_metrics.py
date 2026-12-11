from pathlib import Path

module = Path("07_Machine_Learning/Evaluation/openaq_sensor_readiness.py")
source = module.read_text(encoding="utf-8")
source = source.replace(
    '        location_license_list = location.get("licenses") or []',
    '        coverage = sensor.get("coverage") if isinstance(sensor.get("coverage"), dict) else {}\n'
    '        raw_percent_coverage = coverage.get("percentCoverage")\n'
    "        try:\n"
    "            raw_percent_coverage = float(raw_percent_coverage) if raw_percent_coverage is not None else None\n"
    "        except (TypeError, ValueError):\n"
    "            raw_percent_coverage = None\n"
    '        location_license_list = location.get("licenses") or []',
    1,
)
source = source.replace(
    '            "catalogue_expected_interval": (\n'
    '                ((sensor.get("coverage") or {}).get("expectedInterval"))\n'
    '                if isinstance(sensor.get("coverage"), dict) else None\n'
    "            ),",
    '            "catalogue_expected_interval": coverage.get("expectedInterval"),\n'
    '            "catalogue_expected_count": coverage.get("expectedCount"),\n'
    '            "catalogue_observed_count": coverage.get("observedCount"),\n'
    '            "catalogue_percent_coverage_raw": raw_percent_coverage,\n'
    '            "catalogue_percent_coverage_over_100": (\n'
    "                raw_percent_coverage > 100 if raw_percent_coverage is not None else False\n"
    "            ),",
    1,
)
source = source.replace(
    '        "pm25_sensors_without_observations": int(\n'
    '            ledger.loc[ledger["parameter_name"].astype(str).str.lower().eq("pm25"),\n'
    '                       "historical_unique_event_timestamps"].eq(0).sum()\n'
    "        ),",
    '        "pm25_sensors_without_observations": int(\n'
    '            ledger.loc[ledger["parameter_name"].astype(str).str.lower().eq("pm25"),\n'
    '                       "historical_unique_event_timestamps"].eq(0).sum()\n'
    "        ),\n"
    '        "pm25_sensors_with_live_pm_measurements": int(\n'
    '            ledger.loc[ledger["parameter_name"].astype(str).str.lower().eq("pm25"),\n'
    '                       "live_pm25_pm10_records"].gt(0).sum()\n'
    "        ),\n"
    '        "pm25_sensors_with_inventory_latest_over_24h_old": int(\n'
    "            (\n"
    '                ledger.loc[ledger["parameter_name"].astype(str).str.lower().eq("pm25"),\n'
    '                           "inventory_latest_event_age_hours"] > 24\n'
    "            ).sum()\n"
    "        ),\n"
    '        "sensors_with_catalogue_percent_coverage_over_100": int(\n'
    '            ledger["catalogue_percent_coverage_over_100"].sum()\n'
    "        ),",
    1,
)
module.write_text(source, encoding="utf-8")
print("Added raw catalogue coverage metrics and live/stale PM2.5 counts.")
