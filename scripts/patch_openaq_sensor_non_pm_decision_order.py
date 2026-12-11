from pathlib import Path

path = Path("07_Machine_Learning/Evaluation/openaq_sensor_readiness.py")
source = path.read_text(encoding="utf-8")
old = """    if coordinate_axis_review_required:
        decision = "HOLD_COORDINATE_AXIS_REVIEW"
    elif not has_observations:
        decision = "BLOCKED_NO_MEASUREMENTS"
    elif str(pollutant_code).upper() not in PM_POLLUTANTS:
        decision = "EXCLUDE_NON_PM_TARGET_SENSOR"
    elif not is_monitor:
"""
new = """    if coordinate_axis_review_required:
        decision = "HOLD_COORDINATE_AXIS_REVIEW"
    elif str(pollutant_code).upper() not in PM_POLLUTANTS:
        decision = "EXCLUDE_NON_PM_TARGET_SENSOR"
    elif not has_observations:
        decision = "BLOCKED_NO_MEASUREMENTS"
    elif not is_monitor:
"""
if old not in source:
    raise RuntimeError("Sensor decision order not found.")
path.write_text(source.replace(old, new, 1), encoding="utf-8")
print(
    "Ancillary variables are now classified as out-of-target even when no observations exist."
)
