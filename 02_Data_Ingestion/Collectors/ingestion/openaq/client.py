"""Backward-compatible import alias for the relocated source adapter."""

import sys
from eaqi_source_adapters.openaq import client as _implementation

sys.modules[__name__] = _implementation
