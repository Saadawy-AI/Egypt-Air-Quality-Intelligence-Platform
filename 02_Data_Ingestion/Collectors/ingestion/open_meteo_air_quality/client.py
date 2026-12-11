"""Backward-compatible import alias for the relocated source adapter."""

import sys
from eaqi_source_adapters.open_meteo_air_quality import client as _implementation

sys.modules[__name__] = _implementation
