"""Backward-compatible import alias for the relocated source adapter."""

import sys
from eaqi_source_adapters.open_meteo_weather import client as _implementation

sys.modules[__name__] = _implementation
