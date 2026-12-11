from pathlib import Path

path = Path("scripts/build_openaq_station_reference_view_v1.py")
source = path.read_text(encoding="utf-8")

source = source.replace(
    "import pyarrow.parquet as pq\n",
    "import pandas as pd\nimport pyarrow.parquet as pq\n",
)
source = source.replace(
    'STATION_NAME = "openaq_station_pm25"\n'
    'OUTPUT = V9 / "openaq_station_reference_v1"\n'
    'REPORT = ROOT / "docs/reports/OPENAQ_STATION_REFERENCE_VIEW_V1_2026-12-10.md"',
    'STATION_NAME = "openaq_station_pm25"\n'
    'SPATIAL_AUDIT = ROOT / "data/processed/ml_multisource_v8/openaq_spatial_qa/historical_station_panel_spatial_audit.csv"\n'
    'SPATIAL_AUDIT_REPORT = ROOT / "docs/reports/OPENAQ_V8_HISTORICAL_STATION_SPATIAL_AUDIT_2026-12-10.md"\n'
    'OUTPUT = V9 / "openaq_station_reference_v2"\n'
    'REPORT = ROOT / "docs/reports/OPENAQ_STATION_REFERENCE_VIEW_V2_2026-12-10.md"',
)
source = source.replace(
    "    registry_sha = sha256(PANEL_MANIFEST)\n\n"
    "    bronze = pq.read_table(bronze_path).to_pandas()\n"
    "    historical = pq.read_table(station_path).to_pandas()\n"
    "    view, summary = build_openaq_reference_view(bronze, historical)",
    "    registry_sha = sha256(PANEL_MANIFEST)\n"
    "    if not SPATIAL_AUDIT.is_file() or not SPATIAL_AUDIT_REPORT.is_file():\n"
    '        raise RuntimeError("Verified historical CAPMAS point-in-polygon evidence is missing.")\n'
    "    spatial_audit_sha = sha256(SPATIAL_AUDIT)\n"
    "    spatial_audit = pd.read_csv(SPATIAL_AUDIT)\n"
    '    if spatial_audit.duplicated(["station_id", "location_id"]).any():\n'
    '        raise RuntimeError("Historical spatial audit has duplicate station/location keys.")\n\n'
    "    bronze = pq.read_table(bronze_path).to_pandas()\n"
    "    historical = pq.read_table(station_path).to_pandas()\n"
    "    view, summary = build_openaq_reference_view(bronze, historical, spatial_audit)\n"
    '    summary["spatial_evidence_path"] = SPATIAL_AUDIT.relative_to(ROOT).as_posix()\n'
    '    summary["spatial_evidence_sha256"] = spatial_audit_sha\n'
    '    summary["spatial_evidence_report"] = SPATIAL_AUDIT_REPORT.relative_to(ROOT).as_posix()',
)
source = source.replace(
    '        "source_registry_sha256": registry_sha,\n        "source_panels": {',
    '        "source_registry_sha256": registry_sha,\n'
    '        "source_evidence_artifacts": {\n'
    '            "historical_station_point_in_polygon_audit": {\n'
    '                "path": SPATIAL_AUDIT.relative_to(ROOT).as_posix(),\n'
    '                "sha256": spatial_audit_sha,\n'
    '                "report": SPATIAL_AUDIT_REPORT.relative_to(ROOT).as_posix(),\n'
    "            }\n"
    "        },\n"
    '        "source_panels": {',
)
source = source.replace(
    "# OpenAQ PM2.5/PM10 Lossless Station Reference View v1 — 2026-12-10",
    "# OpenAQ PM2.5/PM10 Lossless Station Reference View v2 — 2026-12-10",
)
source = source.replace(
    '        "- Offline, versioned derived view built from SHA-256/row-count-verified v9 OpenAQ Bronze and historical station panels.",',
    '        "- Offline, versioned derived view built from SHA-256/row-count-verified v9 OpenAQ Bronze and historical station panels.",\n'
    '        "- Spatial qualification uses the separately audited historical CAPMAS 2017 point-in-polygon artifact, matched by station/location and verified by its source report.",\n'
    '        "- A verified original-axis polygon match can clear a missing free-text governorate label for coordinate QA only; it does not approve sensor quality or label use.",\n'
    '        "- The sensor 2003558/location 352828 group remains blocked because the original-axis point is unresolved against an invalid reference geometry and reversed-axis diagnostics indicate a possible axis swap.",',
)
source = source.replace(
    '        "- The previously identified potential axis-inversion group remains held for coordinate review; source coordinates are unchanged.",',
    '        "- The previously identified potential axis-inversion group remains held for coordinate review; source coordinates are unchanged.",\n'
    '        "- Missing governorate text is no longer treated as a spatial failure where the independent original-axis CAPMAS point-in-polygon audit establishes a unique Cairo polygon match; all such observations still require sensor QA.",',
)
path.write_text(source, encoding="utf-8")
print(
    "Patched reference-view runner to use independently audited CAPMAS point-in-polygon evidence and create v2."
)
