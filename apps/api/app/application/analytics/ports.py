"""Composite input ports for cross-context analysis use cases."""

from typing import Protocol

from ...domain.analytics.wave import WaveAnalysisSnapshot
from ..fleet.ports import LocationTelemetryReader
from ..sensors.motion_ports import ImuTelemetryReader
from ..sensors.marine_water_ports import (
    PressureTelemetryReader,
    TemperatureTelemetryReader,
)


class PressureAnalysisReader(PressureTelemetryReader, Protocol):
    """Read pressure telemetry required by sea-state analysis."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...


class TemperatureAnalysisReader(TemperatureTelemetryReader, Protocol):
    """Read temperature telemetry required by temperature analysis."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...


class WaveAnalysisReader(ImuTelemetryReader, LocationTelemetryReader, Protocol):
    """Compose sensor and fleet reads required by wave analysis."""

    def buoy_exists(self, buoy_id: str) -> bool:
        ...


class WaveAnalysisMetrics(Protocol):
    """Publish a completed wave-analysis result to operational metrics."""

    def record_analysis(self, result: WaveAnalysisSnapshot) -> None:
        ...
