"""Backward-compatible import alias for the transport-layer module."""

import sys
from eaqi_transport.Kafka import producer as _implementation

sys.modules[__name__] = _implementation
