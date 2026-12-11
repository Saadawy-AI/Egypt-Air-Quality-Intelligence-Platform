"""Patch the v7 builder so runpy functions write to the intended output directory."""

from pathlib import Path

target = (
    Path(__file__).resolve().parents[1] / "scripts/build_multisource_ml_panels_v7.py"
)
source = target.read_text(encoding="utf-8")
old = (
    '    namespace["OUT"] = OUTPUT\n'
    '    namespace["BUILD_WARNINGS"].clear()\n'
    '    updated_panels, details = namespace["build_bronze_event_panels"]()'
)
new = (
    '    builder = namespace["build_bronze_event_panels"]\n'
    '    builder.__globals__["OUT"] = OUTPUT\n'
    '    builder.__globals__["BUILD_WARNINGS"].clear()\n'
    "    updated_panels, details = builder()"
)
if old not in source:
    raise RuntimeError("Expected v7 builder block was not found; no patch applied.")
target.write_text(source.replace(old, new, 1), encoding="utf-8")
print("Patched builder function globals to target v7 output.")
