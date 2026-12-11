"""Namespace for Kafka and security components owned by Data_Transport."""

from pathlib import Path

_TRANSPORT_ROOT = Path(__file__).resolve().parents[1]
__path__ = [str(_TRANSPORT_ROOT)]
