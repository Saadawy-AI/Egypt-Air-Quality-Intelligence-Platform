from pathlib import Path

path = Path("07_Machine_Learning/Evaluation/openaq_sensor_readiness.py")
source = path.read_text(encoding="utf-8")

old = """        variants = grouped.groupby("_time", dropna=False).apply(
            lambda rows: len(set(zip(rows["_value"], rows["_unit"]))),
            include_groups=False,
        )
        conflict_groups = int((variants > 1).sum())"""
new = """        grouped["_variant_key"] = (
            grouped["_value"].astype("string").fillna("<NA>")
            + "|"
            + grouped["_unit"].astype("string").fillna("<NA>")
        )
        variants = grouped.groupby("_time", dropna=False)["_variant_key"].nunique()
        conflict_groups = int((variants > 1).sum())"""
assert old in source
source = source.replace(old, new, 1)

source = source.replace(
    "    coordinate_audit: pd.DataFrame,\n) -> tuple[pd.DataFrame, dict[str, Any]]:",
    "    coordinate_audit: pd.DataFrame,\n    inventory_observed_at_utc: str | None = None,\n) -> tuple[pd.DataFrame, dict[str, Any]]:",
    1,
)
source = source.replace(
    "    rows: list[dict[str, Any]] = []\n    for sensor_id, sensor",
    "    inventory_observed_at = utc_instant(inventory_observed_at_utc)\n    rows: list[dict[str, Any]] = []\n    for sensor_id, sensor",
    1,
)
source = source.replace(
    '        latest_sensor_time = utc_instant(sensor.get("datetime_last"))\n        monitor = bool(location.get("isMonitor", False))',
    """        latest_sensor_time = utc_instant(sensor.get("datetime_last"))
        latest_sensor_age_hours = (
            round((inventory_observed_at - latest_sensor_time).total_seconds() / 3600.0, 3)
            if inventory_observed_at is not None and latest_sensor_time is not None else None
        )
        live_retrieval_times = [
            utc_instant((record.get("metadata") or {}).get("http_response_received_at_utc"))
            for record in live_pm
        ]
        live_retrieval_times = [instant for instant in live_retrieval_times if instant is not None]
        live_event_ages = [
            (retrieved - event).total_seconds() / 3600.0
            for record in live_pm
            for event, retrieved in [(
                utc_instant(record.get("timestamp")),
                utc_instant((record.get("metadata") or {}).get("http_response_received_at_utc")),
            )]
            if event is not None and retrieved is not None
        ]
        monitor = bool(location.get("isMonitor", False))""",
    1,
)
source = source.replace(
    '            "inventory_last_event_utc": latest_sensor_time.isoformat()\n            if latest_sensor_time is not None else None,',
    '            "inventory_last_event_utc": latest_sensor_time.isoformat()\n            if latest_sensor_time is not None else None,\n            "inventory_latest_event_age_hours": latest_sensor_age_hours,',
    1,
)
source = source.replace(
    '            "live_pm_event_time_max_utc": max(live_times).isoformat() if live_times else None,',
    '            "live_pm_event_time_max_utc": max(live_times).isoformat() if live_times else None,\n            "live_pm_retrieval_time_max_utc": max(live_retrieval_times).isoformat() if live_retrieval_times else None,\n            "live_pm_event_age_hours_max": round(max(live_event_ages), 3) if live_event_ages else None,',
    1,
)
source = source.replace(
    '        "inventory_observed_at_utc": None,',
    '        "inventory_observed_at_utc": inventory_observed_at.isoformat() if inventory_observed_at is not None else None,',
    1,
)
path.write_text(source, encoding="utf-8")
print(
    "Sensor-readiness module v2: temporal conflict grouping, inventory-age and live event-age evidence added."
)
