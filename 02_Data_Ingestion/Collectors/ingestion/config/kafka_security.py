"""Backward-compatible import alias for the transport-layer module."""

import sys
from eaqi_transport.Security import kafka_security as _implementation

sys.modules[__name__] = _implementation
