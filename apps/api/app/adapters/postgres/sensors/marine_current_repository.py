"""SQLAlchemy adapter for marine-current persistence and history queries."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ....application.shared.buoy_activity_ports import BuoyActivityTracker
from ....domain.sensors.marine_current import MarineCurrentTelemetrySnapshot
from ....domain.shared.device import SensorChannel
from .entities import MarineCurrentReadingEntity


class MarineCurrentRepository:
    """Persist current speed/direction samples and refresh buoy activity."""

    def __init__(self, db: Session, buoy_activity: BuoyActivityTracker) -> None:
        self.db = db
        self.buoy_activity = buoy_activity

    def buoy_exists(self, buoy_id: str) -> bool:
        return self.buoy_activity.buoy_exists(buoy_id)

    def add_marine_current(
        self, reading: MarineCurrentTelemetrySnapshot
    ) -> MarineCurrentTelemetrySnapshot:
        entity = MarineCurrentReadingEntity(
            buoy_id=reading.buoy_id,
            current_speed_mps=reading.current_speed_mps,
            current_direction_degrees=reading.current_direction_degrees,
            sensor_channel=reading.sensor_channel,
            device_id=reading.device_id,
            sensor_id=reading.sensor_id,
            firmware_version=reading.firmware_version,
            quality=reading.quality,
            measured_at=reading.measured_at,
        )
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        self.buoy_activity.mark_buoy_seen_by_id(reading.buoy_id, reading.measured_at)
        return MarineCurrentTelemetrySnapshot(
            buoy_id=entity.buoy_id,
            current_speed_mps=entity.current_speed_mps,
            current_direction_degrees=entity.current_direction_degrees,
            measured_at=entity.measured_at,
            sensor_channel=entity.sensor_channel,
            device_id=entity.device_id,
            sensor_id=entity.sensor_id,
            firmware_version=entity.firmware_version,
            quality=entity.quality,
        )

    def list_marine_current(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[MarineCurrentTelemetrySnapshot]:
        query = (
            select(MarineCurrentReadingEntity)
            .where(MarineCurrentReadingEntity.buoy_id == buoy_id)
            .order_by(MarineCurrentReadingEntity.measured_at.desc())
            .limit(limit)
        )
        if sensor_channel is not None:
            query = query.where(MarineCurrentReadingEntity.sensor_channel == sensor_channel)
        return [
            MarineCurrentTelemetrySnapshot(
                buoy_id=entity.buoy_id,
                current_speed_mps=entity.current_speed_mps,
                current_direction_degrees=entity.current_direction_degrees,
                measured_at=entity.measured_at,
                sensor_channel=entity.sensor_channel,
                device_id=entity.device_id,
                sensor_id=entity.sensor_id,
                firmware_version=entity.firmware_version,
                quality=entity.quality,
            )
            for entity in self.db.scalars(query).all()
        ]

    def latest_marine_current(
        self, buoy_id: str, sensor_channel: SensorChannel = "A"
    ) -> MarineCurrentTelemetrySnapshot | None:
        readings = self.list_marine_current(
            buoy_id, limit=1, sensor_channel=sensor_channel
        )
        return readings[0] if readings else None
