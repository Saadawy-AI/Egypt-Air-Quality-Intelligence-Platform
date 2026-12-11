from pathlib import Path

target = (
    Path(__file__).resolve().parents[1]
    / "scripts/audit_openaq_v8_historical_station_spatial_quality.py"
)
text = target.read_text(encoding="utf-8")
old = (
    "    name_agreement_rows = int(\n"
    "        (\n"
    '            result["governorate_metadata_present_rows"]\n'
    '            - result["governorate_metadata_missing_rows"]\n'
    "        ).where(\n"
    '            result["original_axis_name_agreement"], 0\n'
    "        ).sum()\n"
    "    )"
)
new = (
    "    name_agreement_rows = int(\n"
    "        result.loc[\n"
    '            result["original_axis_name_agreement"],\n'
    '            "governorate_metadata_present_rows",\n'
    "        ].sum()\n"
    "    )"
)
if old not in text:
    raise RuntimeError("The row-weighted name-agreement calculation was not found.")
target.write_text(text.replace(old, new, 1), encoding="utf-8")
print("Corrected original-axis metadata agreement row count.")
