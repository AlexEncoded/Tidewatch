"""Application ports for inertial-motion telemetry."""

from collections.abc import Sequence
from typing import Protocol

from ...domain.shared.device import SensorChannel
from ...domain.sensors.imu import ImuTelemetrySnapshot


class ImuTelemetryReader(Protocol):
    def list_imu(
        self,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> Sequence[ImuTelemetrySnapshot]:
        ...


class ImuTelemetryGateway(ImuTelemetryReader, Protocol):
    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def add_imu(self, reading: ImuTelemetrySnapshot) -> ImuTelemetrySnapshot:
        ...
