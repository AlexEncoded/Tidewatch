"""Application ports for acoustic telemetry."""

from collections.abc import Sequence
from typing import Protocol

from ...domain.sensors.acoustic_altimeter import AcousticAltimeterTelemetrySnapshot
from ...domain.shared.device import SensorChannel
from ...domain.sensors.underwater_acoustic import UnderwaterAcousticTelemetrySnapshot


class AcousticAltimeterTelemetryGateway(Protocol):
    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def add_acoustic_altimeter(
        self, reading: AcousticAltimeterTelemetrySnapshot
    ) -> AcousticAltimeterTelemetrySnapshot:
        ...

    def list_acoustic_altimeter(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[AcousticAltimeterTelemetrySnapshot]:
        ...


class UnderwaterAcousticTelemetryGateway(Protocol):
    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def add_underwater_acoustic(
        self, reading: UnderwaterAcousticTelemetrySnapshot
    ) -> UnderwaterAcousticTelemetrySnapshot:
        ...

    def list_underwater_acoustic(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[UnderwaterAcousticTelemetrySnapshot]:
        ...
