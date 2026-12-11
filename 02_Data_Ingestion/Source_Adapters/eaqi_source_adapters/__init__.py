"""Namespace for provider adapters owned by Source_Adapters."""

from pathlib import Path

_ADAPTER_ROOT = Path(__file__).resolve().parents[1]
__path__ = [str(_ADAPTER_ROOT)]
