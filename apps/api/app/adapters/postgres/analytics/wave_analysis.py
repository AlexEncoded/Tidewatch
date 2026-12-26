"""PostgreSQL adapter composing IMU and location histories for wave analysis."""

from datetime import datetime

from ....application.analytics.ports import (
    ImuWaveTelemetryReader,
    LocationAnalysisReader,
)
from ....application.shared.buoy_activity_ports import BuoyActivityTracker
from ....domain.shared.device import SensorChannel
from ....domain.sensors.imu import ImuTelemetrySnapshot
from ....domain.shared.location import LocationTelemetrySnapshot


class WaveAnalysisRepository:
    """Provide wave-analysis inputs from focused PostgreSQL adapters."""

    def __init__(
        self,
        imu_reader: ImuWaveTelemetryReader,
        location_reader: LocationAnalysisReader,
        buoy_activity: BuoyActivityTracker,
    ) -> None:
        self.imu_reader = imu_reader
        self.location_reader = location_reader
        self.buoy_activity = buoy_activity

    def buoy_exists(self, buoy_id: str) -> bool:
        return self.buoy_activity.buoy_exists(buoy_id)

    def list_imu(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[ImuTelemetrySnapshot]:
        return self.imu_reader.list_imu(buoy_id, limit, sensor_channel)

    def list_locations(
        self,
        buoy_id: str,
        limit: int,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[LocationTelemetrySnapshot]:
        return self.location_reader.list_locations(buoy_id, limit, since, until)
