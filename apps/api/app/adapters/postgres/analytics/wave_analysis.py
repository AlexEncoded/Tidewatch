"""PostgreSQL adapter composing IMU and location histories for wave analysis."""

from datetime import datetime

from sqlalchemy.orm import Session

from ....application.shared.buoy_activity_ports import BuoyActivityTracker
from ..fleet.buoy_location_repository import BuoyLocationRepository
from ....domain.shared.device import SensorChannel
from ....domain.sensors.imu import ImuTelemetrySnapshot
from ....domain.shared.location import LocationTelemetrySnapshot
from ..sensors.imu_repository import ImuRepository


class WaveAnalysisRepository:
    """Provide wave-analysis inputs from focused PostgreSQL adapters."""

    def __init__(self, db: Session, buoy_activity: BuoyActivityTracker) -> None:
        self.imu = ImuRepository(db, buoy_activity)
        self.locations = BuoyLocationRepository(db)

    def buoy_exists(self, buoy_id: str) -> bool:
        return self.locations.buoy_exists(buoy_id)

    def list_imu(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[ImuTelemetrySnapshot]:
        return self.imu.list_imu(buoy_id, limit, sensor_channel)

    def list_locations(
        self,
        buoy_id: str,
        limit: int,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[LocationTelemetrySnapshot]:
        return self.locations.list_locations(buoy_id, limit, since, until)
