"""Application ports for water-quality telemetry."""

from collections.abc import Sequence
from typing import Protocol

from ...domain.sensors.chlorophyll_a import ChlorophyllATelemetrySnapshot
from ...domain.sensors.conductivity import ConductivityTelemetrySnapshot
from ...domain.shared.device import SensorChannel
from ...domain.sensors.dissolved_oxygen import DissolvedOxygenTelemetrySnapshot
from ...domain.sensors.ph import PHTelemetrySnapshot
from ...domain.sensors.turbidity import TurbidityTelemetrySnapshot


class TurbidityTelemetryGateway(Protocol):
    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def add_turbidity(
        self, reading: TurbidityTelemetrySnapshot
    ) -> TurbidityTelemetrySnapshot:
        ...

    def list_turbidity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[TurbidityTelemetrySnapshot]:
        ...


class DissolvedOxygenTelemetryGateway(Protocol):
    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def add_dissolved_oxygen(
        self, reading: DissolvedOxygenTelemetrySnapshot
    ) -> DissolvedOxygenTelemetrySnapshot:
        ...

    def list_dissolved_oxygen(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[DissolvedOxygenTelemetrySnapshot]:
        ...


class PHTelemetryGateway(Protocol):
    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def add_ph(self, reading: PHTelemetrySnapshot) -> PHTelemetrySnapshot:
        ...

    def list_ph(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[PHTelemetrySnapshot]:
        ...


class ConductivityTelemetryGateway(Protocol):
    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def add_conductivity(
        self, reading: ConductivityTelemetrySnapshot
    ) -> ConductivityTelemetrySnapshot:
        ...

    def list_conductivity(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[ConductivityTelemetrySnapshot]:
        ...


class ChlorophyllATelemetryGateway(Protocol):
    def buoy_exists(self, buoy_id: str) -> bool:
        ...

    def add_chlorophyll_a(
        self, reading: ChlorophyllATelemetrySnapshot
    ) -> ChlorophyllATelemetrySnapshot:
        ...

    def list_chlorophyll_a(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> Sequence[ChlorophyllATelemetrySnapshot]:
        ...
