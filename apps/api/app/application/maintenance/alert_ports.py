"""Application ports for temperature-anomaly detection and alert storage."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from ...domain.shared.buoy import BuoyIdentitySnapshot
from ...domain.shared.device import SensorChannel
from ...domain.maintenance.temperature_alert import (
    TemperatureAlertSnapshot,
    TemperatureAnomalySnapshot,
    TemperatureAlertStatus,
)
from .contracts import MaintenanceTemperatureReading


class TemperatureAlertsReader(Protocol):
    """Read temperature telemetry and buoy identities for anomaly analysis."""

    def list_temperatures(
        self,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> Sequence[MaintenanceTemperatureReading]:
        ...

    def list_buoy_identities(self) -> Sequence[BuoyIdentitySnapshot]:
        ...


class TemperatureAlertStore(TemperatureAlertsReader, Protocol):
    """Persist and query alerts generated from temperature anomalies."""

    def find_alert(
        self, buoy_id: str, measured_at: datetime
    ) -> TemperatureAlertSnapshot | None:
        ...

    def create_alert(
        self,
        alert: TemperatureAnomalySnapshot,
        reading_measured_at: datetime,
    ) -> TemperatureAlertSnapshot:
        ...

    def list_alerts(
        self, status: TemperatureAlertStatus = "open"
    ) -> Sequence[TemperatureAlertSnapshot]:
        ...

    def resolve_alert(self, alert_id: int) -> TemperatureAlertSnapshot | None:
        ...
