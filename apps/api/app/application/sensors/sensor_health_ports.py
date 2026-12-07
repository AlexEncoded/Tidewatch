"""Application ports for redundant-sensor health evaluation and history."""

from collections.abc import Mapping, Sequence
from typing import Protocol, runtime_checkable

from ...domain.shared.device import SensorChannel
from ...domain.sensors.sensor_family import SensorFamily
from ...domain.shared.reading_quality import MeasuredReading
from ..shared.sensor_telemetry_reader import SensorHealthEvaluationReader
from ...domain.shared.sensor_health import ChannelDecision, MissingSensorChannelLabel
from ...domain.sensors.sensor_health import (
    SensorHealthCheckSnapshot,
    SensorHealthSnapshot,
)
from ...domain.sensors.sensor_health_rules import DegradedSensorName



class SensorHealthMetrics(Protocol):
    """Publish channel completeness and redundant sensor decisions."""

    def record_evaluation(
        self,
        buoy_id: str,
        readings: Mapping[SensorFamily, Mapping[SensorChannel, MeasuredReading | None]],
        degraded_sensors: Sequence[DegradedSensorName],
        missing_sensors: Sequence[MissingSensorChannelLabel],
        decisions: Mapping[SensorFamily, ChannelDecision],
    ) -> None:
        ...


@runtime_checkable
class SensorHealthReader(SensorHealthEvaluationReader, Protocol):
    """Read sensor telemetry and persisted redundant-health checks."""

    def list_sensor_health_checks(
        self, buoy_id: str, limit: int
    ) -> Sequence[SensorHealthCheckSnapshot]:
        ...


class SensorHealthCheckGateway(SensorHealthReader, Protocol):
    """Read health inputs and persist completed health evaluations."""

    def add_sensor_health_check(
        self, health: SensorHealthSnapshot
    ) -> SensorHealthCheckSnapshot:
        ...


@runtime_checkable
class SensorHealthCheckWriter(Protocol):
    """Persist a completed sensor-health evaluation."""

    def add_sensor_health_check(
        self, health: SensorHealthSnapshot
    ) -> SensorHealthCheckSnapshot:
        ...
