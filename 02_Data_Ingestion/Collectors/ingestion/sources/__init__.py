"""Compatibility namespace for the source registry in 01_Data_Sources."""

from pathlib import Path

_ROOT = next(
    (
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "01_Data_Sources" / "Registry").is_dir()
    ),
    None,
)
if _ROOT is None:
    raise RuntimeError("EAQI source registry directory is not available")

__path__ = [str(_ROOT / "01_Data_Sources" / "Registry")]
from .registry import SOURCE_REGISTRY, SUPPORTED_SOURCE_CODES  # noqa: E402

__all__ = ["SOURCE_REGISTRY", "SUPPORTED_SOURCE_CODES"]
