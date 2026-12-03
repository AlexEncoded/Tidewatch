"""Shared contracts exposed by redundant-sensor health evaluation."""

from typing import Literal, NewType


ChannelDecision = Literal["average", "fallback_a", "fallback_b", "invalid"]
SensorHealthStatus = Literal["consistent", "degraded", "insufficient_data"]
MissingSensorChannelLabel = NewType("MissingSensorChannelLabel", str)
