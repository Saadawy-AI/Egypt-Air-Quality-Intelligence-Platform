"""Fix version references in the v8 build orchestration script."""

from pathlib import Path

target = (
    Path(__file__).resolve().parents[1] / "scripts/build_multisource_ml_panels_v8.py"
)
text = target.read_text(encoding="utf-8")
replacements = [
    (
        "Build the v7 multi-source panel refresh",
        "Build the v8 multi-source panel refresh",
    ),
    (
        "Non-Bronze panels are copied byte-for-byte from v6.",
        "Non-Bronze panels are copied byte-for-byte from v7.",
    ),
    ("from v6.", "from v7."),
    (
        "Validated v6 source panels are missing",
        "Validated v7 source panels are missing",
    ),
    ("Copied panel is missing from v7", "Copied panel is missing from v8"),
    ("# Ensure updated output points to v7", "# Ensure updated output points to v8"),
    ("# Prove the mirrored Spark output", "# Prove the mirrored Spark output"),
    ("- Baseline: v6;", "- Baseline: v7;"),
    ("the v6 copy", "the v7 copy"),
    ("from v6", "from v7"),
    ("in v7:", "in v8:"),
    ('"status": "V7_PANEL_REFRESH_COMPLETE"', '"status": "V8_PANEL_REFRESH_COMPLETE"'),
]
for old, new in replacements:
    text = text.replace(old, new)
target.write_text(text, encoding="utf-8")
print({"status": "V8_ORCHESTRATOR_TEXT_FIXED", "path": str(target)})
