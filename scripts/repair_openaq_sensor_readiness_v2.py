from pathlib import Path

p = Path("scripts/audit_openaq_sensor_readiness_v2.py")
s = p.read_text(encoding="utf-8")
old = """        "- The inventory contains provider-supplied coverage.percentCoverage values above 100 (including 218,500); these fields are retained as raw evidence but are not interpreted as percentages or accepted as QA pass criteria.
- The 09:50 UTC inventory snapshot preceded the 14:04 UTC live measurement retrieval; catalogue latest-event time is therefore kept separate from the later live event/retrieval timestamps.
- Calibration, maintenance, QA validation, and direct owner sign-off evidence are not present in the inspected artifacts.","""
new = """        "- The inventory contains provider-supplied coverage.percentCoverage values above 100 (including 218,500); these fields are retained as raw evidence but are not interpreted as percentages or accepted as QA pass criteria.",
        "- The 09:50 UTC inventory snapshot preceded the 14:04 UTC live measurement retrieval; catalogue latest-event time is therefore kept separate from the later live event/retrieval timestamps.",
        "- Calibration, maintenance, QA validation, and direct owner sign-off evidence are not present in the inspected artifacts.","""
if old not in s:
    raise RuntimeError("Invalid multiline report block was not found.")
s = s.replace(old, new, 1)
s = s.replace(
    '"|---|---|---|---:|---:|---|---|---|",',
    '"|---|---|---|---:|---:|---|---:|---|---:|---|---|",',
    1,
)
p.write_text(s, encoding="utf-8")
print("Repaired v2 report strings and table divider.")
