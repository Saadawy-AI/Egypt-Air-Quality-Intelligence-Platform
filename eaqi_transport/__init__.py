"""Import namespace for runtime components under 03_Data_Transport."""

from pathlib import Path

_ROOT = next(
    (p for p in Path(__file__).resolve().parents if (p / "03_Data_Transport").is_dir()),
    None,
)
if _ROOT is None:
    raise RuntimeError("EAQI 03_Data_Transport directory is not available")
__path__ = [str(_ROOT / "03_Data_Transport")]
