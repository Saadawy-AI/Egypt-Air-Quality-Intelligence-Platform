"""Backward-compatible public import for forecast-vintage snapshot archive helpers."""

from ingestion.utils.forecast_vintage_archive import build_snapshot, write_snapshot

__all__ = ["build_snapshot", "write_snapshot"]
