from pathlib import Path

target = (
    Path(__file__).resolve().parents[1] / "scripts/build_multisource_ml_panels_v9.py"
)
text = target.read_text(encoding="utf-8")
replacements = [
    (
        'SOURCE = ROOT / "data/processed/ml_multisource_v7"',
        'SOURCE = ROOT / "data/processed/ml_multisource_v8"',
    ),
    ("v9_openaq_catalogue_response_lineage", "v9_openaq_coordinate_qa"),
    ("v9 OpenAQ Catalogue Response Lineage Refresh", "v9 OpenAQ Coordinate QA Refresh"),
]
for old, new in replacements:
    if old not in text:
        raise RuntimeError(f"Missing v9 orchestrator text fragment: {old!r}")
    text = text.replace(old, new, 1)
target.write_text(text, encoding="utf-8")
print("Corrected v9 baseline and coordinate-QA refresh labels.")
