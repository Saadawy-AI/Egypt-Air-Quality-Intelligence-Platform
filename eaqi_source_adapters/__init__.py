"""Import namespace for provider adapters under 02_Data_Ingestion."""

from pathlib import Path

_ROOT = next(
    (
        p
        for p in Path(__file__).resolve().parents
        if (p / "02_Data_Ingestion" / "Source_Adapters").is_dir()
    ),
    None,
)
if _ROOT is None:
    raise RuntimeError("EAQI Source_Adapters directory is not available")
__path__ = [str(_ROOT / "02_Data_Ingestion" / "Source_Adapters")]
