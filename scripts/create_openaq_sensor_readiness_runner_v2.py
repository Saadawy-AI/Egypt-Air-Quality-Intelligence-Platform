from pathlib import Path

source_path = Path("scripts/audit_openaq_sensor_readiness_v1.py")
target_path = Path("scripts/audit_openaq_sensor_readiness_v2.py")
source = source_path.read_text(encoding="utf-8")

replacements = [
    ('openaq_sensor_readiness_v1"', 'openaq_sensor_readiness_v2"'),
    (
        "OPENAQ_SENSOR_READINESS_LEDGER_V1_2026-12-10.md",
        "OPENAQ_SENSOR_READINESS_LEDGER_V2_2026-12-10.md",
    ),
    (
        "OPENAQ_SENSOR_READINESS_LEDGER_V1_COMPLETE",
        "OPENAQ_SENSOR_READINESS_LEDGER_V2_COMPLETE",
    ),
    (
        "# OpenAQ Sensor Readiness Evidence Ledger v1 — 2026-12-10",
        "# OpenAQ Sensor Readiness Evidence Ledger v2 — 2026-12-10",
    ),
    (
        "- Observed timestamp spacing is descriptive only; it is not assumed to prove the instrument's configured averaging interval or calibration.",
        "- Observed timestamp spacing is descriptive only; it does not prove the configured averaging interval or calibration.",
    ),
    (
        "- Calibration, maintenance, QA validation, and direct owner sign-off evidence are not present in the inspected artifacts.",
        "- The inventory contains provider-supplied coverage.percentCoverage values above 100 (including 218,500); these fields are retained as raw evidence but are not interpreted as percentages or accepted as QA pass criteria.\n"
        "- The 09:50 UTC inventory snapshot preceded the 14:04 UTC live measurement retrieval; catalogue latest-event time is therefore kept separate from the later live event/retrieval timestamps.\n"
        "- Calibration, maintenance, QA validation, and direct owner sign-off evidence are not present in the inspected artifacts.",
    ),
    (
        "| Sensor | Location | Provider / owner | Provider monitor flag | Historical unique timestamps | Last source event (UTC) | CAPMAS / coordinate finding | Decision |",
        "| Sensor | Location | Provider / owner | Monitor flag | Historical timestamps | Catalogue latest event (UTC) | Catalogue age at snapshot (h) | Latest live PM event (UTC) | Live event age at response (h) | CAPMAS / coordinate | Decision |",
    ),
    (
        '''            f"| {row['sensor_id']} | {row['location_name']} | {provider_owner} "
            f"| {row['is_monitor']} | {row['historical_unique_event_timestamps']} "
            f"| {row['inventory_last_event_utc']} | {coord} | {row['decision']} |"''',
        '''            f"| {row['sensor_id']} | {row['location_name']} | {provider_owner} "
            f"| {row['is_monitor']} | {row['historical_unique_event_timestamps']} "
            f"| {row['inventory_last_event_utc']} | {row['inventory_latest_event_age_hours']} "
            f"| {row['live_pm_event_time_max_utc']} | {row['live_pm_event_age_hours_max']} "
            f"| {coord} | {row['decision']} |"''',
    ),
    (
        "- Sensor 2003558 / location 352828 remains quarantined pending coordinate-order verification against trusted provider evidence.",
        "- Sensor 2003558 / location 352828 remains quarantined pending coordinate-order verification; the live latest response was about 28,127 hours old at retrieval and must not be treated as a current PM2.5 measurement.",
    ),
    (
        "- Sensor 7041505 / location 1621200 is a provider-marked monitor and has historical Cairo polygon membership, but its latest recorded event is from 2025-03-04; sensor QA/calibration approval remains absent.",
        "- Sensor 7041505 / location 1621200 is provider-marked monitor and has historical Cairo polygon membership, but its latest recorded event is from 2025-03-04 and the live latest response was about 15,506 hours old at retrieval; sensor QA/calibration approval remains absent.",
    ),
    (
        "- Sensor 17538372 / location 6528506 is provider-marked non-monitor and is a low-cost AirGradient reference site. It may support exploratory reference comparisons only; it is not approved ground truth.",
        "- Sensor 17538372 / location 6528506 is provider-marked non-monitor and is a low-cost AirGradient reference site. The live PM2.5 event at 13:00 UTC was retrieved at 14:04 UTC (about 1.07 hours after event time); it remains reference-only and is not approved ground truth.",
    ),
]
for old, new in replacements:
    if old not in source:
        raise RuntimeError(f"Expected source fragment not found: {old[:100]!r}")
    source = source.replace(old, new, 1)

target_path.write_text(source, encoding="utf-8")
print(f"Created {target_path}")
